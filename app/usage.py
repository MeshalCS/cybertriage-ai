"""Token and latency measurement for experiments (Stage 6+).

The M1 experiments read ``usage_metadata`` from messages left in the state, which misses
structured-output calls (the intent classifier) and calls inside nested graphs. This
callback handler sees every chat-model call instead, and records which graph node made
it. Stage 12 builds the full run trace on top of it.
"""
import threading
import time

from langchain_core.callbacks import BaseCallbackHandler

# USD per 1M tokens, checked on https://developers.openai.com/api/docs/pricing on 2026-11-09.
PRICE_PER_1M = {
    "gpt-4.1-mini": {"input": 0.40, "cached_input": 0.10, "output": 1.60},
    "text-embedding-3-small": {"input": 0.02, "cached_input": 0.02, "output": 0.0},
}


def price_for(model_name: str | None) -> dict | None:
    """Match a dated model name such as gpt-4.1-mini-2025-04-14 to its price row."""
    if not model_name:
        return None
    for prefix in sorted(PRICE_PER_1M, key=len, reverse=True):
        if model_name.startswith(prefix):
            return PRICE_PER_1M[prefix]
    return None


def call_cost_usd(model_name, input_tokens, output_tokens, cached_tokens=0) -> float | None:
    price = price_for(model_name)
    if price is None:
        return None
    uncached = max(0, input_tokens - cached_tokens)
    return (
        uncached * price["input"] + cached_tokens * price["cached_input"] + output_tokens * price["output"]
    ) / 1_000_000


class UsageCollector(BaseCallbackHandler):
    """Collect one record per chat-model call: node, model, tokens, messages sent, latency."""

    def __init__(self):
        self.calls: list[dict] = []
        self.tool_calls: list[dict] = []
        self._pending: dict = {}
        self._tool_pending: dict = {}
        self._lock = threading.Lock()

    def on_chat_model_start(self, serialized, messages, *, run_id, parent_run_id=None, tags=None, metadata=None, **kwargs):
        metadata = metadata or {}
        with self._lock:
            self._pending[run_id] = {
                "node": metadata.get("langgraph_node"),
                "namespace": metadata.get("langgraph_checkpoint_ns", ""),
                "messages_sent": len(messages[0]) if messages else 0,
                "started": time.perf_counter(),
            }

    def on_llm_end(self, response, *, run_id, **kwargs):
        with self._lock:
            pending = self._pending.pop(run_id, None)
        if pending is None:
            return
        message = None
        try:
            message = response.generations[0][0].message
        except (IndexError, AttributeError):
            message = None
        usage = getattr(message, "usage_metadata", None) or {}
        model_name = (getattr(message, "response_metadata", None) or {}).get("model_name")
        if not model_name and response.llm_output:
            model_name = response.llm_output.get("model_name")
        cached = (usage.get("input_token_details") or {}).get("cache_read", 0) or 0
        record = {
            "node": pending["node"],
            "namespace": pending["namespace"],
            "model": model_name,
            "messages_sent": pending["messages_sent"],
            "input_tokens": usage.get("input_tokens"),
            "output_tokens": usage.get("output_tokens"),
            "cached_input_tokens": cached,
            "latency_s": round(time.perf_counter() - pending["started"], 4),
            "usage_reported": bool(usage),
        }
        with self._lock:
            self.calls.append(record)

    def on_llm_error(self, error, *, run_id, **kwargs):
        with self._lock:
            pending = self._pending.pop(run_id, None)
            if pending is not None:
                self.calls.append({**pending, "error": repr(error), "usage_reported": False})

    # Tool calls are recorded too, including those made inside a graph invoked from a node
    # (for example the Stage 9 executor), which never appear in the outer graph's messages.
    def on_tool_start(self, serialized, input_str, *, run_id, parent_run_id=None, tags=None, metadata=None, inputs=None, **kwargs):
        metadata = metadata or {}
        with self._lock:
            self._tool_pending[run_id] = {
                "name": (serialized or {}).get("name") or kwargs.get("name"),
                "args": inputs if inputs is not None else input_str,
                "node": metadata.get("langgraph_node"),
                "namespace": metadata.get("langgraph_checkpoint_ns", ""),
                "started": time.perf_counter(),
            }

    def on_tool_end(self, output, *, run_id, **kwargs):
        # A short preview of the result: validation errors are returned as output, not raised (Stage 13).
        self._finish_tool(run_id, error=None, output=str(getattr(output, "content", output))[:300])

    def on_tool_error(self, error, *, run_id, **kwargs):
        self._finish_tool(run_id, error=repr(error))

    def _finish_tool(self, run_id, error, output=None):
        with self._lock:
            pending = self._tool_pending.pop(run_id, None)
            if pending is None:
                return
            started = pending.pop("started")
            self.tool_calls.append({**pending, "latency_s": round(time.perf_counter() - started, 4), "error": error,
                                    "output_preview": output})

    def summary(self) -> dict:
        """Totals over all recorded calls. Token totals are None if any call lacked usage."""
        complete = bool(self.calls) and all(call.get("usage_reported") for call in self.calls)
        totals = {
            "llm_calls": len(self.calls),
            "usage_complete": complete,
            "input_tokens": None,
            "output_tokens": None,
            "cached_input_tokens": None,
            "total_tokens": None,
            "cost_usd": None,
        }
        if complete:
            totals["input_tokens"] = sum(call["input_tokens"] for call in self.calls)
            totals["output_tokens"] = sum(call["output_tokens"] for call in self.calls)
            totals["cached_input_tokens"] = sum(call["cached_input_tokens"] for call in self.calls)
            totals["total_tokens"] = totals["input_tokens"] + totals["output_tokens"]
            costs = [
                call_cost_usd(call["model"], call["input_tokens"], call["output_tokens"], call["cached_input_tokens"])
                for call in self.calls
            ]
            totals["cost_usd"] = round(sum(costs), 6) if all(cost is not None for cost in costs) else None
        return totals
