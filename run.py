"""Terminal runner for the progressively built CyberTriage graphs.

Stages 1-5 answer one request per invoke (no memory). From Stage 6 the runner keeps a
conversation thread in a checkpointer (SQLite by default, so it survives a restart).
"""
import argparse
import uuid
from contextlib import contextmanager

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError

from app.graph import (
    build_graph,
    build_prebuilt_agent,
    build_stage02_graph,
    build_stage03_graph,
    build_stage04_graph,
    build_stage05_graph,
    build_stage06_graph,
    invoke_stage05,
    invoke_with_budget,
)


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
}
LATEST_STAGE = max(MEMORY_BUILDERS)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="CyberTriage AI terminal runner")
    parser.add_argument("--stage", type=int, choices=sorted({**GRAPH_BUILDERS, **MEMORY_BUILDERS}), default=LATEST_STAGE)
    parser.add_argument("--question", help="Run one request instead of starting a prompt loop")
    parser.add_argument("--stream", action="store_true", help="Stream Stage 2 node updates")
    parser.add_argument("--diagram", action="store_true", help="Print the compiled graph as Mermaid")
    parser.add_argument("--prebuilt", action="store_true", help="Use create_agent for Stage 5 comparison")
    parser.add_argument("--recursion-limit", type=int, default=12)
    parser.add_argument("--thread", help="Stage 6+: continue this thread id (for example after a restart)")
    parser.add_argument("--db", default="memory.db", help="Stage 6+: SQLite checkpoint file (default: memory.db)")
    parser.add_argument("--in-memory", action="store_true", help="Stage 6+: keep checkpoints in RAM only")
    return parser.parse_args(argv)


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


class MemorySession:
    """One analyst's terminal session over a checkpointed graph."""

    def __init__(self, graph, thread_id=None, recursion_limit: int = 12, write=print):
        self.graph = graph
        self.thread_id = thread_id or new_thread_id()
        self.recursion_limit = recursion_limit
        self.write = write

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
        try:
            result = invoke_with_budget(
                self.graph,
                {"messages": [HumanMessage(content=command)]},
                self.config,
                recursion_limit=self.recursion_limit,
            )
        except RuntimeError as error:
            self.write(f"run failed> {error}")
            return True
        messages = result.get("messages", [])
        if messages:
            self.write(f"agent> {messages[-1].content}")
        if result.get("error"):
            self.write(f"error> {result['error']}")
        return True


@contextmanager
def open_checkpointer(db_path: str, in_memory: bool):
    if in_memory:
        yield InMemorySaver()
        return
    from langgraph.checkpoint.sqlite import SqliteSaver

    with SqliteSaver.from_conn_string(db_path) as saver:
        yield saver


def run_memory_session(args, read=input, write=print) -> None:
    with open_checkpointer(args.db, args.in_memory) as checkpointer:
        graph = MEMORY_BUILDERS[args.stage](checkpointer=checkpointer)
        session = MemorySession(graph, thread_id=args.thread, recursion_limit=args.recursion_limit, write=write)
        where = "RAM only" if args.in_memory else args.db
        write(f"thread> {session.thread_id} (checkpoints: {where}; resume with --thread {session.thread_id})")
        if args.question:
            session.handle(args.question)
            return
        write("commands: /new starts a new thread, /state, /history, exit")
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
                args.recursion_limit,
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
