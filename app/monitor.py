"""Tracing and run logs (Stage 12+).

``run_traced`` follows the tutorial starter: it streams the graph with
``stream_mode=["updates", "custom"]`` and appends one JSON line per run with route,
nodes, tool calls, custom events, tokens, latency, cost, status and answer. Additions:

* tokens come from a callback on every model call (``TraceCollector``), so structured-output
  calls (routers, planner, judge) and calls inside nested graphs are counted;
* each node's duration is recorded, including nodes inside subgraphs, so the slowest node
  can be found from the log;
* ``subgraphs=True`` and a ``values`` stream give events and the final state even for
  graphs without a checkpointer (the Stage 3/5 versions evaluated in Stage 13);
* an interrupt (Stage 11 approval) is logged as status ``interrupted`` with its payload;
* the user id is stored only as a short hash, and no prompts, keys or configs are logged.
"""
import hashlib
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from langchain_core.messages import AIMessage
from langgraph.errors import GraphRecursionError
from langgraph.types import Command

from app.usage import UsageCollector, call_cost_usd

DEFAULT_LOG = Path(__file__).resolve().parent.parent / "eval" / "traces.jsonl"


def emit(event: str, **data) -> None:
    """Send a custom event to the run's stream; does nothing outside a running graph.

    Outside a graph LangGraph raises RuntimeError (no runnable context) or KeyError (a
    runnable context without a graph runtime, e.g. ``tool.invoke`` in a test). Observability
    must never break a run, so any failure to emit is ignored.
    """
    try:
        from langgraph.config import get_stream_writer

        get_stream_writer()({"event": event, **data})
    except Exception:
        pass


def _node_path(namespace: str) -> str:
    """'planner:<id>|executor:<id>|agent:<id>' -> 'planner/executor/agent'."""
    return "/".join(part.split(":")[0] for part in namespace.split("|") if part)


class TraceCollector(UsageCollector):
    """UsageCollector plus the wall-clock duration of every graph node (at any depth)."""

    def __init__(self):
        super().__init__()
        self.node_runs: list[dict] = []
        self._node_pending: dict = {}

    def on_chain_start(self, serialized, inputs, *, run_id, parent_run_id=None, tags=None, metadata=None, **kwargs):
        metadata = metadata or {}
        node = metadata.get("langgraph_node")
        if node and kwargs.get("name") == node:
            with self._lock:
                self._node_pending[run_id] = (_node_path(metadata.get("langgraph_checkpoint_ns", node)) or node, time.perf_counter())

    def _finish_node(self, run_id, error):
        with self._lock:
            pending = self._node_pending.pop(run_id, None)
            if pending is not None:
                path, started = pending
                self.node_runs.append({"node": path, "seconds": round(time.perf_counter() - started, 4), "error": error})

    def on_chain_end(self, outputs, *, run_id, **kwargs):
        self._finish_node(run_id, None)

    def on_chain_error(self, error, *, run_id, **kwargs):
        # GraphInterrupt is raised to pause a run; it is not an error of the node.
        self._finish_node(run_id, None if type(error).__name__ == "GraphInterrupt" else repr(error)[:300])

    def node_timings(self) -> dict:
        timings = {}
        for run in self.node_runs:
            entry = timings.setdefault(run["node"], {"runs": 0, "total_s": 0.0, "max_s": 0.0})
            entry["runs"] += 1
            entry["total_s"] = round(entry["total_s"] + run["seconds"], 4)
            entry["max_s"] = max(entry["max_s"], run["seconds"])
        return timings


def hash_user(user_id: str | None) -> str | None:
    return hashlib.sha256(user_id.encode()).hexdigest()[:12] if user_id else None


def _describe_input(inputs) -> tuple[str, bool]:
    if isinstance(inputs, Command):
        return f"(resume: {json.dumps(inputs.resume, default=str)[:300]})", True
    messages = (inputs or {}).get("messages") or []
    return (str(messages[-1].content) if messages else ""), False


def run_traced(graph, inputs, config: dict, context=None, log=DEFAULT_LOG, *, version: str | None = None,
               recursion_limit: int | None = None) -> dict:
    """Run one request (or a resume) with streaming, log it as one JSON line, and return the record.

    The returned dict also carries ``_values`` (final state) and ``_interrupts`` (pending
    interrupts) for the caller; those two keys are not written to the log.
    """
    text, resumed = _describe_input(inputs)
    configurable = config.get("configurable") or {}
    run = {
        "run_id": str(uuid.uuid4()),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "version": version,
        "thread_id": configurable.get("thread_id"),
        "user": hash_user(getattr(context, "user_id", None)),
        "input": text,
        "resume": resumed,
        "nodes": [],
        "tool_calls": [],
        "events": [],
    }
    collector = TraceCollector()
    run_config = {**config, "callbacks": [*(config.get("callbacks") or []), collector]}
    if recursion_limit:
        run_config["recursion_limit"] = recursion_limit
    values, interrupts = None, []
    started = time.perf_counter()
    try:
        stream = graph.stream(inputs, run_config, context=context, stream_mode=["updates", "custom", "values"], subgraphs=True)
        for namespace, mode, chunk in stream:
            path = "/".join(part.split(":")[0] for part in namespace)
            if mode == "custom":
                run["events"].append({**chunk, "where": path or "root"})
            elif mode == "values":
                if not namespace:
                    values = chunk
            else:
                for node, update in chunk.items():
                    if node == "__interrupt__":
                        if not namespace:
                            interrupts = list(update)
                        continue
                    run["nodes"].append(f"{path}/{node}" if path else node)
        run["status"] = "interrupted" if interrupts else "ok"
    except GraphRecursionError as error:
        run["status"], run["error"] = "error", f"recursion_limit: {error}"[:500]
        _close_turn_after_budget(graph, run_config)
    except Exception as error:  # recorded, never hidden
        run["status"], run["error"] = "error", repr(error)[:500]
    run["latency_s"] = round(time.perf_counter() - started, 3)
    if getattr(graph, "checkpointer", None) and run["thread_id"]:
        state = graph.get_state(run_config)
        values = state.values
        interrupts = list(state.interrupts) if run["status"] != "error" else []
        if interrupts and run["status"] == "ok":
            run["status"] = "interrupted"
    usage = collector.summary()
    run.update({
        "tokens_in": usage["input_tokens"],
        "tokens_out": usage["output_tokens"],
        "tokens_cached": usage["cached_input_tokens"],
        "usage_complete": usage["usage_complete"],
        "cost_usd": usage["cost_usd"],
        "llm_calls": [
            {"node": _node_path(call["namespace"]) or call["node"], "input_tokens": call.get("input_tokens"),
             "output_tokens": call.get("output_tokens"), "latency_s": call.get("latency_s")}
            for call in collector.calls
        ],
        "tool_calls": [{"name": call["name"], "args": call["args"], "node": _node_path(call["namespace"]) or call["node"],
                        "error": call["error"], "output_preview": call.get("output_preview")} for call in collector.tool_calls],
        "node_timings": collector.node_timings(),
    })
    values = values or {}
    run["route"] = values.get("intent")
    run["complexity"] = values.get("complexity")
    messages = values.get("messages") or []
    run["answer"] = messages[-1].content if messages and isinstance(messages[-1], AIMessage) and not interrupts else None
    run["interrupt"] = [item.value for item in interrupts] or None
    run["approvals"] = values.get("approvals") or []
    if log:
        path = Path(log)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(run, default=str) + "\n")
    return {**run, "_values": values, "_interrupts": interrupts}


def _close_turn_after_budget(graph, config: dict) -> None:
    """Same clean-up as invoke_with_budget: keep a checkpointed thread valid after a step-budget stop."""
    if getattr(graph, "checkpointer", None) and (config.get("configurable") or {}).get("thread_id"):
        from app.graph import STEP_BUDGET_MESSAGE, _close_incomplete_turn

        _close_incomplete_turn(graph, config, AIMessage(content=STEP_BUDGET_MESSAGE))


__all__ = ["DEFAULT_LOG", "TraceCollector", "call_cost_usd", "emit", "hash_user", "run_traced"]
