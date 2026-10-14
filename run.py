"""Terminal runner for the progressively built Stage 1-5 graphs."""
import argparse

from langchain_core.messages import HumanMessage
from langgraph.errors import GraphRecursionError

from app.graph import (
    build_graph,
    build_prebuilt_agent,
    build_stage02_graph,
    build_stage03_graph,
    build_stage04_graph,
    build_stage05_graph,
    invoke_stage05,
)


GRAPH_BUILDERS = {
    1: build_graph,
    2: build_stage02_graph,
    3: build_stage03_graph,
    4: build_stage04_graph,
    5: build_stage05_graph,
}


def parse_args():
    parser = argparse.ArgumentParser(description="CyberTriage AI terminal runner")
    parser.add_argument("--stage", type=int, choices=GRAPH_BUILDERS, default=5)
    parser.add_argument("--question", help="Run one request instead of starting a prompt loop")
    parser.add_argument("--stream", action="store_true", help="Stream Stage 2 node updates")
    parser.add_argument("--diagram", action="store_true", help="Print the compiled graph as Mermaid")
    parser.add_argument("--prebuilt", action="store_true", help="Use create_agent for Stage 5 comparison")
    parser.add_argument("--recursion-limit", type=int, default=12)
    return parser.parse_args()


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


def main():
    args = parse_args()
    if args.stream and args.stage != 2:
        raise SystemExit("--stream is currently intended for --stage 2.")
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