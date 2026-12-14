"""Terminal runner for the progressively built CyberTriage graphs.

Stages 1-5 answer one request per invoke (no memory). From Stage 6 the runner keeps a
conversation thread in a checkpointer (SQLite by default, so it survives a restart).
"""
import argparse
import json
import re
import uuid
from contextlib import contextmanager

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.types import Command

from app.graph import (
    build_graph,
    build_prebuilt_agent,
    build_stage02_graph,
    build_stage03_graph,
    build_stage04_graph,
    build_stage05_graph,
    build_stage06_graph,
    build_stage07_graph,
    build_stage08_graph,
    build_stage09_graph,
    build_stage10_graph,
    build_stage11_graph,
    build_stage12_graph,
    build_stage13_graph,
    build_stage14_graph,
    build_stage15_graph,
    build_stage16_graph,
    invoke_stage05,
    invoke_with_budget,
)
from app.nodes import PROFILE_KEY, profile_namespace
from app.state import Context


GRAPH_BUILDERS = {
    1: build_graph,
    2: build_stage02_graph,
    3: build_stage03_graph,
    4: build_stage04_graph,
    5: build_stage05_graph,
}
# Stage 6+: builders take a checkpointer and every call carries a thread_id.
MEMORY_BUILDERS = {
    6: build_stage06_graph,
    7: build_stage07_graph,
    8: build_stage08_graph,
    9: build_stage09_graph,
    10: build_stage10_graph,
    11: build_stage11_graph,
    12: build_stage12_graph,
    13: build_stage13_graph,
    14: build_stage14_graph,
    15: build_stage15_graph,
    16: build_stage16_graph,
}
# Stage 7+: a long-term store and a runtime Context(user_id) chosen at start-up.
CONTEXT_STAGES = {stage for stage in MEMORY_BUILDERS if stage >= 7}
LATEST_STAGE = max(MEMORY_BUILDERS)
USER_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.@-]{1,64}$")
# Stage 9+ graphs contain the planner (up to 1 + 2 x 8 steps inside its subgraph).
PLANNER_STAGES = {stage for stage in MEMORY_BUILDERS if stage >= 9}
# Stage 11+: write actions pause for a human decision.
APPROVAL_STAGES = {stage for stage in MEMORY_BUILDERS if stage >= 11}
# Stage 12+: every run is traced to a JSONL log.
TRACED_STAGES = {stage for stage in MEMORY_BUILDERS if stage >= 12}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="CyberTriage AI terminal runner")
    parser.add_argument("--stage", type=int, choices=sorted({**GRAPH_BUILDERS, **MEMORY_BUILDERS}), default=LATEST_STAGE)
    parser.add_argument("--question", help="Run one request instead of starting a prompt loop")
    parser.add_argument("--stream", action="store_true", help="Stream Stage 2 node updates")
    parser.add_argument("--diagram", action="store_true", help="Print the compiled graph as Mermaid")
    parser.add_argument("--prebuilt", action="store_true", help="Use create_agent for Stage 5 comparison")
    parser.add_argument("--recursion-limit", type=int, default=None, help="step budget (default 12; 60 from Stage 9)")
    parser.add_argument("--thread", help="Stage 6+: continue this thread id (for example after a restart)")
    parser.add_argument("--db", default="memory.db", help="Stage 6+: SQLite checkpoint file (default: memory.db)")
    parser.add_argument("--in-memory", action="store_true", help="Stage 6+: keep checkpoints in RAM only")
    parser.add_argument("--user", help="Stage 7+: analyst id (asked at start-up when omitted)")
    parser.add_argument("--role", default="analyst", choices=["analyst", "viewer"],
                        help="Stage 14+: the user's role; a viewer can only read (set by the app, never by the chat)")
    parser.add_argument("--trace-log", default="eval/traces.jsonl", help="Stage 12+: JSONL trace file")
    return parser.parse_args(argv)


def default_recursion_limit(stage: int) -> int:
    return 60 if stage in PLANNER_STAGES else 12


def build_selected_graph(stage: int, prebuilt: bool = False):
    if prebuilt:
        if stage != 5:
            raise ValueError("--prebuilt is available only with --stage 5.")
        return build_prebuilt_agent()
    return GRAPH_BUILDERS[stage]()


def run_request(graph, stage: int, question: str, recursion_limit: int, stream: bool, prebuilt: bool):
    inputs = {"messages": [HumanMessage(content=question)]}
    if stage == 5 and not prebuilt:
        return invoke_stage05(inputs, recursion_limit=recursion_limit)
    if stream:
        final_update = {}
        for update in graph.stream(
            inputs,
            {"recursion_limit": recursion_limit},
            stream_mode="updates",
        ):
            node_name, values = next(iter(update.items()))
            print(f"[{node_name}] {values}")
            final_update.update(values or {})
        return final_update
    return graph.invoke(inputs, {"recursion_limit": recursion_limit})


# ---------------------------------------------------------------- Stage 6+ sessions

def new_thread_id() -> str:
    return str(uuid.uuid4())


def format_state(values: dict, width: int = 160) -> str:
    """Readable dump of graph.get_state(config).values."""
    lines = []
    for key, value in values.items():
        if key == "messages":
            lines.append(f"messages ({len(value)}):")
            for index, message in enumerate(value):
                text = str(message.content).replace("\n", " ")
                calls = getattr(message, "tool_calls", None)
                suffix = f" tool_calls={[call['name'] for call in calls]}" if calls else ""
                lines.append(f"  [{index}] {message.type}: {text[:width]}{suffix}")
        else:
            lines.append(f"{key}: {value}")
    return "\n".join(lines) if lines else "(empty state)"


def make_terminal_decider(read, write):
    """Ask the human at the terminal to approve, reject (with a reason) or edit a paused write."""

    def decide(payload: dict) -> dict:
        write("APPROVAL NEEDED> " + payload.get("question", "Approve these actions?"))
        for call in payload.get("tool_calls", []):
            write(f"  - {call['name']}({json.dumps(call['args'])})")
        while True:
            answer = read("approve / reject / edit? ").strip().lower()
            if answer in {"approve", "a"}:
                return {"action": "approve"}
            if answer in {"reject", "r"}:
                return {"action": "reject", "reason": read("reason> ").strip() or "rejected at the terminal"}
            if answer in {"edit", "e"}:
                calls = []
                for call in payload.get("tool_calls", []):
                    while True:
                        raw = read(f"new JSON args for {call['name']} (Enter keeps {json.dumps(call['args'])})> ").strip()
                        try:
                            args = json.loads(raw) if raw else call["args"]
                        except json.JSONDecodeError as error:
                            write(f"edit> not valid JSON: {error}")
                            continue
                        if isinstance(args, dict):
                            break
                        write("edit> arguments must be a JSON object")
                    calls.append({"name": call["name"], "args": args, "id": call["id"]})
                return {"action": "edit", "tool_calls": calls}
            write("approval> please answer approve, reject or edit")

    return decide


class MemorySession:
    """One analyst's terminal session over a checkpointed graph."""

    def __init__(self, graph, thread_id=None, recursion_limit: int = 12, write=print, context=None, store=None, decide=None,
                 trace_log=None, version=None):
        self.graph = graph
        self.thread_id = thread_id or new_thread_id()
        self.recursion_limit = recursion_limit
        self.write = write
        self.context = context  # Stage 7+: Context(user_id) set by the application, never by the model
        self.store = store
        self.decide = decide  # Stage 11+: payload -> {"action": "approve" | "reject" | "edit", ...}
        self.trace_log = trace_log  # Stage 12+: every run is written to this JSONL log
        self.version = version

    def _invoke(self, inputs) -> dict:
        if not self.trace_log:
            return invoke_with_budget(self.graph, inputs, self.config, context=self.context, recursion_limit=self.recursion_limit)
        from app.monitor import run_traced

        run = run_traced(self.graph, inputs, self.config, self.context, log=self.trace_log, version=self.version,
                         recursion_limit=self.recursion_limit)
        tokens = (run["tokens_in"] or 0) + (run["tokens_out"] or 0)
        cost = f"{run['cost_usd']:.5f}" if run["cost_usd"] is not None else "n/a"
        self.write(f"trace> {run['status']}, {run['latency_s']} s, {tokens} tokens, USD {cost}, "
                   f"complexity={run['complexity']}, route={run['route']}, {len(run['tool_calls'])} tool calls")
        result = dict(run["_values"])
        if run["_interrupts"]:
            result["__interrupt__"] = run["_interrupts"]
        if run["status"] == "error":
            result["error"] = run.get("error")
        return result

    def _resolve_interrupts(self, result: dict) -> dict:
        """Stage 11: while the run is paused for approval, ask for a decision and resume the same thread."""
        while result.get("__interrupt__"):
            if self.decide is None:
                self.write("approval> paused for approval, but this session cannot ask for decisions")
                return result
            decision = self.decide(result["__interrupt__"][0].value)
            self.write(f"approval> {decision.get('action')}")
            result = self._invoke(Command(resume=decision))
        return result

    def _report(self, result: dict) -> None:
        messages = result.get("messages", [])
        if messages:
            self.write(f"agent> {messages[-1].content}")
        if result.get("error"):
            self.write(f"error> {result['error']}")

    def resume_pending(self) -> bool:
        """After a restart (--thread), finish an approval that was still waiting. Returns True if one was."""
        state = self.graph.get_state(self.config)
        if not state.interrupts:
            return False
        self.write("approval> this thread has a pending approval from an earlier session")
        decision = self.decide(state.interrupts[0].value) if self.decide else None
        if decision is None:
            return True
        self.write(f"approval> {decision.get('action')}")
        self._report(self._resolve_interrupts(self._invoke(Command(resume=decision))))
        return True

    @property
    def config(self) -> dict:
        return {"configurable": {"thread_id": self.thread_id}}

    def handle(self, text: str) -> bool:
        """Run one command or request. Returns False when the session should end."""
        command = text.strip()
        if command.lower() in {"exit", "quit"}:
            return False
        if not command:
            return True
        if command == "/new":
            self.thread_id = new_thread_id()
            self.write(f"thread> new thread {self.thread_id}")
            return True
        if command == "/state":
            self.write(format_state(self.graph.get_state(self.config).values))
            return True
        if command == "/history":
            count = len(list(self.graph.get_state_history(self.config)))
            self.write(f"history> {count} checkpoints in thread {self.thread_id}")
            return True
        if command in {"/profile", "/forget"}:
            if self.context is None or self.store is None:
                self.write(f"{command[1:]}> long-term memory starts at Stage 7")
                return True
            namespace = profile_namespace(self.context.user_id)
            if command == "/forget":
                self.store.delete(namespace, PROFILE_KEY)
                self.write(f"forget> deleted the stored profile of {self.context.user_id}")
            else:
                item = self.store.get(namespace, PROFILE_KEY)
                self.write(f"profile> {self.context.user_id}: {item.value if item else '(none stored)'}")
            return True
        try:
            result = self._resolve_interrupts(self._invoke({"messages": [HumanMessage(content=command)]}))
        except RuntimeError as error:
            self.write(f"run failed> {error}")
            return True
        self._report(result)
        return True


@contextmanager
def open_persistence(db_path: str, in_memory: bool):
    """Yield (checkpointer, store). SQLite keeps both conversations and profiles across restarts."""
    if in_memory:
        from langgraph.store.memory import InMemoryStore

        yield InMemorySaver(), InMemoryStore()
        return
    from langgraph.checkpoint.sqlite import SqliteSaver
    from langgraph.store.sqlite import SqliteStore

    with SqliteSaver.from_conn_string(db_path) as saver, SqliteStore.from_conn_string(db_path) as store:
        store.setup()
        yield saver, store


def ask_user_id(read, write, given=None) -> str:
    """The terminal's stand-in for a login: the app, not the model, decides who the user is."""
    user_id = (given or "").strip()
    while not USER_ID_PATTERN.fullmatch(user_id):
        if user_id:
            write("user> use 1-64 letters, digits, '.', '_', '-' or '@'")
        user_id = read("analyst id> ").strip()
    return user_id


def run_memory_session(args, read=input, write=print) -> None:
    with open_persistence(args.db, args.in_memory) as (checkpointer, store):
        context = None
        if args.stage in CONTEXT_STAGES:
            context = Context(user_id=ask_user_id(read, write, args.user), role=args.role)
            graph = MEMORY_BUILDERS[args.stage](checkpointer=checkpointer, store=store)
        else:
            graph = MEMORY_BUILDERS[args.stage](checkpointer=checkpointer)
        session = MemorySession(
            graph,
            thread_id=args.thread,
            recursion_limit=args.recursion_limit or default_recursion_limit(args.stage),
            write=write,
            context=context,
            store=store if context else None,
            decide=make_terminal_decider(read, write) if args.stage in APPROVAL_STAGES else None,
            trace_log=args.trace_log if args.stage in TRACED_STAGES else None,
            version=f"stage-{args.stage:02d}",
        )
        where = "RAM only" if args.in_memory else args.db
        write(f"thread> {session.thread_id} (checkpoints: {where}; resume with --thread {session.thread_id})")
        if context:
            write(f"user> {context.user_id}")
        if args.thread and args.stage in APPROVAL_STAGES:
            session.resume_pending()
        if args.question:
            session.handle(args.question)
            return
        extra = ", /profile, /forget" if context else ""
        write(f"commands: /new starts a new thread, /state, /history{extra}, exit")
        while True:
            try:
                text = read("you> ")
            except (EOFError, KeyboardInterrupt):
                write("")
                return
            if not session.handle(text):
                return


def main():
    args = parse_args()
    if args.stream and args.stage != 2:
        raise SystemExit("--stream is currently intended for --stage 2.")
    if args.stage in MEMORY_BUILDERS:
        if args.prebuilt:
            raise SystemExit("--prebuilt is available only with --stage 5.")
        if args.diagram:
            print(MEMORY_BUILDERS[args.stage](checkpointer=InMemorySaver()).get_graph(xray=True).draw_mermaid())
            return
        run_memory_session(args)
        return
    try:
        if args.diagram and args.prebuilt:
            from langchain_core.language_models.fake_chat_models import FakeListChatModel

            graph = build_prebuilt_agent(model=FakeListChatModel(responses=["diagram only"]))
        else:
            graph = build_selected_graph(args.stage, prebuilt=args.prebuilt)
    except RuntimeError as error:
        raise SystemExit(str(error)) from error
    except ValueError as error:
        raise SystemExit(str(error)) from error

    if args.diagram:
        print(graph.get_graph().draw_mermaid())
        return

    def handle(question: str):
        try:
            result = run_request(
                graph,
                args.stage,
                question,
                args.recursion_limit or default_recursion_limit(args.stage),
                args.stream,
                args.prebuilt,
            )
        except GraphRecursionError:
            print("agent> Graph stopped at the configured step budget; the request is incomplete.")
            return
        except RuntimeError as error:
            print(f"run failed> {error}")
            return
        messages = result.get("messages", [])
        if messages:
            print("agent>", messages[-1].content)
        if result.get("error"):
            print("error>", result["error"])

    if args.question:
        handle(args.question)
        return

    while True:
        try:
            question = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if question.lower() in {"exit", "quit"}:
            return
        if question:
            handle(question)


if __name__ == "__main__":
    main()
