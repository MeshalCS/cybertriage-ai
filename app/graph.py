"""build_graph(): all the wiring lives here. You write this file."""
from langchain_core.messages import AIMessage
from langgraph.errors import GraphRecursionError
from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import ToolNode, tools_condition

from app.llm import get_model
from app.nodes import (
    ORIGINAL_INTENT_DESCRIPTIONS,
    REVISED_INTENT_DESCRIPTIONS,
    analyze,
    call_model,
    generate,
    make_classifier_node,
    make_intent_answer,
    review,
    final_answer,
    react_agent,
    tool_agent_stage04,
)
from app.state import State
from app.tools import STAGE04_TOOLS, TOOLS


def build_graph():
    builder = StateGraph(State)
    builder.add_node("model", call_model)
    builder.add_edge(START, "model")
    builder.add_edge("model", END)
    return builder.compile()


def build_stage02_graph():
    builder = StateGraph(State)
    builder.add_node("analyze", analyze)
    builder.add_node("generate", generate)
    builder.add_node("review", review)
    builder.add_edge(START, "analyze")
    builder.add_edge("analyze", "generate")
    builder.add_edge("generate", "review")
    builder.add_edge("review", END)
    return builder.compile()


def build_stage03_graph(descriptions=None):
    intent_descriptions = descriptions or REVISED_INTENT_DESCRIPTIONS
    builder = StateGraph(State)
    builder.add_node("classify", make_classifier_node(intent_descriptions))
    answer_nodes = {
        "alert_explanation": make_intent_answer(
            "Explain the meaning of the requested alert using only supplied evidence."
        ),
        "severity_analysis": make_intent_answer(
            "Explain severity or priority cautiously and distinguish recorded severity from your assessment."
        ),
        "alert_statistics": make_intent_answer(
            "For this stage there is no data tool; explain that exact statistics need the synthetic dataset."
        ),
        "investigation": make_intent_answer(
            "Organize a cautious investigation plan and clearly separate facts from recommendations."
        ),
        "general": make_intent_answer(
            "Answer general cybersecurity concepts without asserting facts about local alerts."
        ),
    }
    for intent, node in answer_nodes.items():
        builder.add_node(f"answer_{intent}", node)
        builder.add_edge(f"answer_{intent}", END)
    builder.add_edge(START, "classify")
    builder.add_conditional_edges(
        "classify",
        lambda state: state["intent"],
        {intent: f"answer_{intent}" for intent in answer_nodes},
    )
    return builder.compile()


def build_stage03_classifier_graph(descriptions=None):
    """Build the Stage 3 classifier-only graph used for routing evaluation."""
    intent_descriptions = descriptions or REVISED_INTENT_DESCRIPTIONS
    builder = StateGraph(State)
    builder.add_node("classify", make_classifier_node(intent_descriptions))
    builder.add_edge(START, "classify")
    builder.add_edge("classify", END)
    return builder.compile()


def _stage04_route(state: State) -> str:
    return "tools" if tools_condition(state) == "tools" else "final_answer"


def build_stage04_graph(descriptions=None):
    intent_descriptions = descriptions or REVISED_INTENT_DESCRIPTIONS
    builder = StateGraph(State)
    builder.add_node("classify", make_classifier_node(intent_descriptions))
    builder.add_node("tool_agent", tool_agent_stage04)
    builder.add_node("tools", ToolNode(STAGE04_TOOLS))
    builder.add_node("final_answer", final_answer)
    builder.add_node(
        "answer_general",
        make_intent_answer(
            "Answer the general cybersecurity concept without claiming access to local records."
        ),
    )
    builder.add_edge(START, "classify")
    builder.add_conditional_edges(
        "classify",
        lambda state: state["intent"],
        {
            "alert_explanation": "tool_agent",
            "severity_analysis": "tool_agent",
            "alert_statistics": "tool_agent",
            "investigation": "tool_agent",
            "general": "answer_general",
        },
    )
    builder.add_conditional_edges(
        "tool_agent", _stage04_route, {"tools": "tools", "final_answer": "final_answer"}
    )
    builder.add_edge("tools", "final_answer")
    builder.add_edge("final_answer", END)
    builder.add_edge("answer_general", END)
    return builder.compile()


def build_stage05_graph(descriptions=None):
    intent_descriptions = descriptions or REVISED_INTENT_DESCRIPTIONS
    builder = StateGraph(State)
    builder.add_node("classify", make_classifier_node(intent_descriptions))
    builder.add_node("agent", react_agent)
    builder.add_node("tools", ToolNode(TOOLS))
    builder.add_node(
        "answer_general",
        make_intent_answer(
            "Answer the general cybersecurity concept without claiming access to local records."
        ),
    )
    builder.add_edge(START, "classify")
    builder.add_conditional_edges(
        "classify",
        lambda state: state["intent"],
        {
            "alert_explanation": "agent",
            "severity_analysis": "agent",
            "alert_statistics": "agent",
            "investigation": "agent",
            "general": "answer_general",
        },
    )
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")
    builder.add_edge("answer_general", END)
    return builder.compile()


def invoke_stage05(inputs: dict, recursion_limit: int = 12) -> dict:
    """Run the handwritten ReAct graph and return a clear bounded-loop failure."""
    try:
        return build_stage05_graph().invoke(inputs, {"recursion_limit": recursion_limit})
    except GraphRecursionError:
        return {
            "messages": [
                AIMessage(
                    content=(
                        "I could not complete this investigation within the configured "
                        "step budget. No conclusion should be inferred from this incomplete run."
                    )
                )
            ],
            "error": "recursion_limit",
        }


def build_prebuilt_agent(model=None):
    """Build LangChain's prebuilt agent for architecture comparison only."""
    from langchain.agents import create_agent

    configured_model = model if model is not None else get_model()
    return create_agent(
        configured_model,
        tools=TOOLS,
        system_prompt=(
            "Investigate synthetic cybersecurity alerts using read-only tools. "
            "Never present synthetic records as real incidents."
        ),
    )


# ---------------------------------------------------------------- Stage 6+ (M2)
# The Stage 1-5 builders above are kept unchanged (historical versions).
from langchain_core.messages import ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from app.nodes import (
    GENERAL_INSTRUCTIONS,
    MAX_HISTORY_MESSAGES,
    REACT_INSTRUCTIONS,
    make_agent_node,
    make_answer_node,
)

STEP_BUDGET_MESSAGE = (
    "I could not complete this investigation within the configured "
    "step budget. No conclusion should be inferred from this incomplete run."
)
DATA_INTENTS = ("alert_explanation", "severity_analysis", "alert_statistics", "investigation")


def _compile(builder, checkpointer, persist: bool, **kwargs):
    if not persist:
        return builder.compile(**kwargs)
    return builder.compile(checkpointer=checkpointer or InMemorySaver(), **kwargs)


def build_stage06_graph(checkpointer=None, *, persist: bool = True, max_messages=MAX_HISTORY_MESSAGES):
    """Stage 6: the Stage 5 router and ReAct loop, compiled with a checkpointer.

    ``persist=False`` compiles without a checkpointer (the experiment's baseline).
    ``max_messages=None`` turns history trimming off.
    """
    builder = StateGraph(State)
    builder.add_node("classify", make_classifier_node(REVISED_INTENT_DESCRIPTIONS))
    builder.add_node("agent", make_agent_node(TOOLS, instructions=REACT_INSTRUCTIONS, max_messages=max_messages))
    builder.add_node("tools", ToolNode(TOOLS))
    builder.add_node("answer_general", make_answer_node(GENERAL_INSTRUCTIONS, max_messages=max_messages))
    builder.add_edge(START, "classify")
    builder.add_conditional_edges(
        "classify",
        lambda state: state["intent"],
        {**{intent: "agent" for intent in DATA_INTENTS}, "general": "answer_general"},
    )
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")
    builder.add_edge("answer_general", END)
    return _compile(builder, checkpointer, persist)


def _close_incomplete_turn(graph, config: dict, notice: AIMessage) -> None:
    """After a step-budget stop, answer any dangling tool call and end the turn.

    Without this, the saved thread would end with an AI tool call that has no
    ToolMessage, and the next model call on the same thread would be rejected.
    Writing the update as the agent node lets the agent's own edge decide what
    runs next; the notice has no tool calls, so the Stage 6 thread becomes idle.
    """
    state = graph.get_state(config)
    messages = state.values.get("messages", [])
    answered = {message.tool_call_id for message in messages if isinstance(message, ToolMessage)}
    last = messages[-1] if messages else None
    fills = []
    if isinstance(last, AIMessage) and last.tool_calls:
        fills = [
            ToolMessage(content="Not executed: the step budget ran out.", tool_call_id=call["id"])
            for call in last.tool_calls
            if call["id"] not in answered
        ]
    as_node = "agent" if "agent" in graph.get_graph().nodes else None
    graph.update_state(config, {"messages": [*fills, notice]}, as_node=as_node)


def invoke_with_budget(graph, inputs, config=None, *, context=None, recursion_limit: int = 12) -> dict:
    """Invoke any stage graph with a step budget and an explicit incomplete-run result."""
    run_config = {**(config or {}), "recursion_limit": recursion_limit}
    try:
        if context is None:
            return graph.invoke(inputs, run_config)
        return graph.invoke(inputs, run_config, context=context)
    except GraphRecursionError:
        notice = AIMessage(content=STEP_BUDGET_MESSAGE)
        thread_id = (run_config.get("configurable") or {}).get("thread_id")
        if getattr(graph, "checkpointer", None) and thread_id:
            _close_incomplete_turn(graph, run_config, notice)
            return {**graph.get_state(run_config).values, "error": "recursion_limit"}
        return {"messages": [notice], "error": "recursion_limit"}


# ---------------------------------------------------------------- Stage 7: long-term memory
from langgraph.store.memory import InMemoryStore

from app.nodes import load_profile, remember
from app.state import Context


def build_stage07_graph(checkpointer=None, store=None, *, persist: bool = True, max_messages=MAX_HISTORY_MESSAGES):
    """Stage 7: Stage 6 plus a per-analyst profile in a long-term store.

    START -> load_profile -> classify -> (agent <-> tools | answer_general) -> remember -> END.
    The analyst comes from ``context=Context(user_id=...)`` at invoke time, never from the chat.
    """
    builder = StateGraph(State, context_schema=Context)
    builder.add_node("load_profile", load_profile)
    builder.add_node("classify", make_classifier_node(REVISED_INTENT_DESCRIPTIONS))
    builder.add_node(
        "agent", make_agent_node(TOOLS, instructions=REACT_INSTRUCTIONS, max_messages=max_messages, use_profile=True)
    )
    builder.add_node("tools", ToolNode(TOOLS))
    builder.add_node(
        "answer_general", make_answer_node(GENERAL_INSTRUCTIONS, max_messages=max_messages, use_profile=True)
    )
    builder.add_node("remember", remember)
    builder.add_edge(START, "load_profile")
    builder.add_edge("load_profile", "classify")
    builder.add_conditional_edges(
        "classify",
        lambda state: state["intent"],
        {**{intent: "agent" for intent in DATA_INTENTS}, "general": "answer_general"},
    )
    builder.add_conditional_edges("agent", tools_condition, {"tools": "tools", "__end__": "remember"})
    builder.add_edge("tools", "agent")
    builder.add_edge("answer_general", "remember")
    builder.add_edge("remember", END)
    return _compile(builder, checkpointer, persist, store=store if store is not None else InMemoryStore())


# ---------------------------------------------------------------- Stage 8: retrieval (RAG)
from app.nodes import (
    POLICY_AWARE_INTENT_DESCRIPTIONS,
    RAG_AGENT_INSTRUCTIONS,
    grounded_answer,
    make_intent_classifier,
    make_retrieve_node,
)
from app.rag import DEFAULT_CHUNK_SIZE, make_search_policies_tool, search_policies

# The tutorial adds search_policies to TOOLS. A new list keeps the Stage 5-7 builders unchanged.
RAG_TOOLS = [*TOOLS, search_policies]


def rag_tools(chunk_size: int = DEFAULT_CHUNK_SIZE) -> list:
    return RAG_TOOLS if chunk_size == DEFAULT_CHUNK_SIZE else [*TOOLS, make_search_policies_tool(chunk_size)]


def build_stage08_graph(
    checkpointer=None,
    store=None,
    *,
    persist: bool = True,
    max_messages=MAX_HISTORY_MESSAGES,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    policy_route: str = "workflow",
):
    """Stage 8: Stage 7 plus a sixth intent, ``policy``, answered from the policy corpus.

    ``policy_route="workflow"`` (the tutorial wiring): policy -> retrieve -> grounded_answer.
    ``policy_route="agent"`` (experiment variant, agentic RAG): policy -> agent, which decides
    when to call search_policies. The agent has search_policies in both variants.
    """
    if policy_route not in {"workflow", "agent"}:
        raise ValueError("policy_route must be 'workflow' or 'agent'")
    tools = rag_tools(chunk_size)
    builder = StateGraph(State, context_schema=Context)
    builder.add_node("load_profile", load_profile)
    builder.add_node("classify", make_intent_classifier(POLICY_AWARE_INTENT_DESCRIPTIONS))
    builder.add_node(
        "agent", make_agent_node(tools, instructions=RAG_AGENT_INSTRUCTIONS, max_messages=max_messages, use_profile=True)
    )
    builder.add_node("tools", ToolNode(tools))
    builder.add_node(
        "answer_general", make_answer_node(GENERAL_INSTRUCTIONS, max_messages=max_messages, use_profile=True)
    )
    builder.add_node("remember", remember)
    routes = {**{intent: "agent" for intent in DATA_INTENTS}, "general": "answer_general"}
    if policy_route == "workflow":
        builder.add_node("retrieve", make_retrieve_node(chunk_size))
        builder.add_node("grounded_answer", grounded_answer)
        builder.add_edge("retrieve", "grounded_answer")
        builder.add_edge("grounded_answer", "remember")
        routes["policy"] = "retrieve"
    else:
        routes["policy"] = "agent"
    builder.add_edge(START, "load_profile")
    builder.add_edge("load_profile", "classify")
    builder.add_conditional_edges("classify", lambda state: state["intent"], routes)
    builder.add_conditional_edges("agent", tools_condition, {"tools": "tools", "__end__": "remember"})
    builder.add_edge("tools", "agent")
    builder.add_edge("answer_general", "remember")
    builder.add_edge("remember", END)
    return _compile(builder, checkpointer, persist, store=store if store is not None else InMemoryStore())


def build_workflow_rag_graph(chunk_size: int = DEFAULT_CHUNK_SIZE):
    """Minimal workflow RAG (START -> retrieve -> grounded_answer -> END) for the chunk-size experiment."""
    builder = StateGraph(State)
    builder.add_node("retrieve", make_retrieve_node(chunk_size))
    builder.add_node("grounded_answer", grounded_answer)
    builder.add_edge(START, "retrieve")
    builder.add_edge("retrieve", "grounded_answer")
    builder.add_edge("grounded_answer", END)
    return builder.compile()


# ---------------------------------------------------------------- Stage 9: planning
from app.planning import make_executor, planner, replanner, should_continue


def build_agent_graph(tools=None, *, instructions: str = RAG_AGENT_INSTRUCTIONS, max_messages=MAX_HISTORY_MESSAGES):
    """The Stage 5 ReAct loop (agent <-> tools) with the grown tool list, as its own graph.

    Compiled without a checkpointer: used as ``react_graph`` inside the Stage 9 executor,
    and as the plain-loop baseline in the Stage 9 experiment.
    """
    tools = RAG_TOOLS if tools is None else tools
    builder = StateGraph(State)
    builder.add_node("agent", make_agent_node(tools, instructions=instructions, max_messages=max_messages))
    builder.add_node("tools", ToolNode(tools))
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")
    return builder.compile()


def _add_planning_nodes(builder, react_graph, done_node: str) -> None:
    builder.add_node("planner", planner)
    builder.add_node("executor", make_executor(react_graph))
    builder.add_node("replanner", replanner)
    builder.add_edge("planner", "executor")
    builder.add_edge("executor", "replanner")
    builder.add_conditional_edges("replanner", should_continue, {"executor": "executor", "__end__": done_node})


def build_planner_graph(react_graph=None):
    """Plan-then-execute on its own: START -> planner -> executor -> replanner -> (executor | END)."""
    builder = StateGraph(State)
    _add_planning_nodes(builder, react_graph or build_agent_graph(), END)
    builder.add_edge(START, "planner")
    return builder.compile()


def build_stage09_graph(checkpointer=None, store=None, *, persist: bool = True, max_messages=MAX_HISTORY_MESSAGES):
    """Stage 9: Stage 8 with multi-step ``investigation`` requests sent to the planner sub-flow.

    investigation -> planner -> executor (ReAct agent) -> replanner -> (executor | remember).
    The other intents keep their Stage 8 paths.
    """
    builder = StateGraph(State, context_schema=Context)
    builder.add_node("load_profile", load_profile)
    builder.add_node("classify", make_intent_classifier(POLICY_AWARE_INTENT_DESCRIPTIONS))
    builder.add_node(
        "agent", make_agent_node(RAG_TOOLS, instructions=RAG_AGENT_INSTRUCTIONS, max_messages=max_messages, use_profile=True)
    )
    builder.add_node("tools", ToolNode(RAG_TOOLS))
    builder.add_node("retrieve", make_retrieve_node())
    builder.add_node("grounded_answer", grounded_answer)
    builder.add_node(
        "answer_general", make_answer_node(GENERAL_INSTRUCTIONS, max_messages=max_messages, use_profile=True)
    )
    builder.add_node("remember", remember)
    _add_planning_nodes(builder, build_agent_graph(), "remember")
    builder.add_edge(START, "load_profile")
    builder.add_edge("load_profile", "classify")
    builder.add_conditional_edges(
        "classify",
        lambda state: state["intent"],
        {
            "alert_explanation": "agent",
            "severity_analysis": "agent",
            "alert_statistics": "agent",
            "investigation": "planner",
            "policy": "retrieve",
            "general": "answer_general",
        },
    )
    builder.add_conditional_edges("agent", tools_condition, {"tools": "tools", "__end__": "remember"})
    builder.add_edge("tools", "agent")
    builder.add_edge("retrieve", "grounded_answer")
    builder.add_edge("grounded_answer", "remember")
    builder.add_edge("answer_general", "remember")
    builder.add_edge("remember", END)
    return _compile(builder, checkpointer, persist, store=store if store is not None else InMemoryStore())


# ---------------------------------------------------------------- Stage 10: hybrid architecture
from app.nodes import classify_complexity, make_one_round_tool_node, workflow_answer
from app.state import ArchitectureInput, ArchitectureOutput

ARCHITECTURE_ROUTES = {"simple": "direct_answer", "predictable": "workflow", "complex": "planner"}


def build_direct_graph(max_messages=MAX_HISTORY_MESSAGES):
    """Direct LLM architecture: one model call, no tools (Stage 1 with a system prompt and memory)."""
    builder = StateGraph(State, input_schema=ArchitectureInput, output_schema=ArchitectureOutput)
    builder.add_node(
        "direct_answer", make_answer_node(GENERAL_INSTRUCTIONS, max_messages=max_messages, use_profile=True)
    )
    builder.add_edge(START, "direct_answer")
    builder.add_edge("direct_answer", END)
    return builder.compile()


def _after_tool_step(state: State) -> str:
    return "tools" if tools_condition(state) == "tools" else "__end__"


def build_workflow_graph(max_messages=MAX_HISTORY_MESSAGES):
    """Deterministic workflow architecture: fixed paths, no loops.

    classify -> policy: retrieve -> grounded_answer | data: one tool round -> answer | general: answer.
    The model fills in each step, but the code fixes which steps run (Stages 3, 4 and 8).
    """
    builder = StateGraph(State, input_schema=ArchitectureInput, output_schema=ArchitectureOutput)
    builder.add_node("classify", make_intent_classifier(POLICY_AWARE_INTENT_DESCRIPTIONS))
    builder.add_node("retrieve", make_retrieve_node())
    builder.add_node("grounded_answer", grounded_answer)
    builder.add_node("tool_step", make_one_round_tool_node(RAG_TOOLS, max_messages))
    builder.add_node("tools", ToolNode(RAG_TOOLS))
    builder.add_node("workflow_answer", workflow_answer)
    builder.add_node(
        "answer_general", make_answer_node(GENERAL_INSTRUCTIONS, max_messages=max_messages, use_profile=True)
    )
    builder.add_edge(START, "classify")
    builder.add_conditional_edges(
        "classify",
        lambda state: state["intent"],
        {**{intent: "tool_step" for intent in DATA_INTENTS}, "policy": "retrieve", "general": "answer_general"},
    )
    builder.add_edge("retrieve", "grounded_answer")
    builder.add_edge("grounded_answer", END)
    builder.add_conditional_edges("tool_step", _after_tool_step, {"tools": "tools", "__end__": END})
    builder.add_edge("tools", "workflow_answer")
    builder.add_edge("workflow_answer", END)
    builder.add_edge("answer_general", END)
    return builder.compile()


def build_planner_subgraph(react_graph=None):
    """The Stage 9 planner as a hybrid subgraph; its I/O views keep past_steps out of the parent."""
    builder = StateGraph(State, input_schema=ArchitectureInput, output_schema=ArchitectureOutput)
    _add_planning_nodes(builder, react_graph or build_agent_graph(), END)
    builder.add_edge(START, "planner")
    return builder.compile()


def route_by_complexity(state: State) -> str:
    return state["complexity"]


def build_hybrid_graph(checkpointer=None, store=None, *, memory: bool = True, persist: bool = True):
    """Route each request to the cheapest architecture: simple -> direct, predictable -> workflow,
    complex -> planner. Each architecture is a compiled subgraph used as a node.

    ``memory=False`` drops load_profile/remember and the checkpointer (the experiment version).
    """
    builder = StateGraph(State, context_schema=Context) if memory else StateGraph(State)
    builder.add_node("classify_complexity", classify_complexity)
    builder.add_node("direct_answer", build_direct_graph())
    builder.add_node("workflow", build_workflow_graph())
    builder.add_node("planner", build_planner_subgraph())
    first, last = "classify_complexity", END
    if memory:
        builder.add_node("load_profile", load_profile)
        builder.add_node("remember", remember)
        builder.add_edge("load_profile", "classify_complexity")
        builder.add_edge("remember", END)
        first, last = "load_profile", "remember"
    builder.add_edge(START, first)
    builder.add_conditional_edges("classify_complexity", route_by_complexity, ARCHITECTURE_ROUTES)
    for node in ARCHITECTURE_ROUTES.values():
        builder.add_edge(node, last)
    if not memory:
        return builder.compile()
    return _compile(builder, checkpointer, persist, store=store if store is not None else InMemoryStore())


def build_stage10_graph(checkpointer=None, store=None, *, persist: bool = True):
    """Stage 10: the hybrid system with short- and long-term memory."""
    return build_hybrid_graph(checkpointer, store, memory=True, persist=persist)


def build_architecture_versions() -> dict:
    """The four systems compared in the Stage 10 experiment (single-turn, no memory nodes)."""
    return {
        "direct": build_direct_graph(),
        "workflow": build_workflow_graph(),
        "agent": build_agent_graph(),
        "hybrid": build_hybrid_graph(memory=False),
    }


# ---------------------------------------------------------------- Stage 11: human oversight
from app.nodes import OVERSIGHT_AGENT_INSTRUCTIONS, OVERSIGHT_COMPLEXITY_DESCRIPTIONS, approval, make_complexity_classifier, route_after_agent
from app.planning import make_executor
from app.state import OversightOutput
from app.tools import WRITE_TOOL_LIST

# Read tools (incl. search_policies) plus the two mocked write tools.
OVERSIGHT_TOOLS = [*RAG_TOOLS, *WRITE_TOOL_LIST]


def build_oversight_agent_graph(checkpointer=None, *, max_messages=MAX_HISTORY_MESSAGES):
    """The ReAct loop with write tools behind an approval interrupt (tutorial Stage 11 wiring).

    agent -> route_after_agent: no calls -> END, write tool -> approval, read tools -> tools.
    approval -> Command(goto="tools" | "agent"). Needs a checkpointer to pause: pass one, or
    use it inside a graph that has one (it then inherits the parent's).
    """
    builder = StateGraph(State)
    builder.add_node("agent", make_agent_node(OVERSIGHT_TOOLS, instructions=OVERSIGHT_AGENT_INSTRUCTIONS, max_messages=max_messages))
    builder.add_node("tools", ToolNode(OVERSIGHT_TOOLS))
    builder.add_node("approval", approval, destinations=("tools", "agent"))
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", route_after_agent, {"approval": "approval", "tools": "tools", "__end__": END})
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=checkpointer)


def build_oversight_planner_subgraph(react_graph=None):
    """The Stage 9 planner whose executor uses the approval-guarded agent; returns approval decisions."""
    builder = StateGraph(State, input_schema=ArchitectureInput, output_schema=OversightOutput)
    builder.add_node("planner", planner)
    builder.add_node("executor", make_executor(react_graph or build_oversight_agent_graph(), collect_approvals=True))
    builder.add_node("replanner", replanner)
    builder.add_edge(START, "planner")
    builder.add_edge("planner", "executor")
    builder.add_edge("executor", "replanner")
    builder.add_conditional_edges("replanner", should_continue, {"executor": "executor", "__end__": END})
    return builder.compile()


def build_stage11_graph(checkpointer=None, store=None, *, persist: bool = True):
    """Stage 11: the Stage 10 hybrid with human approval before any write action.

    Write requests are 'complex', so they reach the planner, whose agent can call the write
    tools only through the approval interrupt. The direct and workflow paths have no write tools.
    """
    builder = StateGraph(State, context_schema=Context)
    builder.add_node("load_profile", load_profile)
    builder.add_node("classify_complexity", make_complexity_classifier(OVERSIGHT_COMPLEXITY_DESCRIPTIONS))
    builder.add_node("direct_answer", build_direct_graph())
    builder.add_node("workflow", build_workflow_graph())
    builder.add_node("planner", build_oversight_planner_subgraph())
    builder.add_node("remember", remember)
    builder.add_edge(START, "load_profile")
    builder.add_edge("load_profile", "classify_complexity")
    builder.add_conditional_edges("classify_complexity", route_by_complexity, ARCHITECTURE_ROUTES)
    for node in ARCHITECTURE_ROUTES.values():
        builder.add_edge(node, "remember")
    builder.add_edge("remember", END)
    return _compile(builder, checkpointer, persist, store=store if store is not None else InMemoryStore())


# ---------------------------------------------------------------- Stage 12: monitoring
def build_stage12_graph(checkpointer=None, store=None, *, persist: bool = True):
    """Stage 12: the Stage 11 system, observed.

    Monitoring wraps the graph rather than changing its wiring: every run goes through
    app.monitor.run_traced (JSONL trace, node timings, tokens, cost), and nodes emit custom
    events (retrieval, approvals, plan lifecycle) that the trace records.
    """
    return build_stage11_graph(checkpointer, store, persist=persist)


# ---------------------------------------------------------------- Stage 11 hardening and Stage 13 fix
from app.nodes import make_guarded_complexity_classifier, route_after_agent_guarded, write_guard


def build_guarded_agent_graph(checkpointer=None, *, max_messages=MAX_HISTORY_MESSAGES):
    """The Stage 11 approval-guarded ReAct loop with a deterministic write guard in front of approval.

    agent -> route_after_agent_guarded: no calls -> END, read tools -> tools, write tool -> write_guard.
    write_guard -> approval when every proposed write matches the analyst's request (action, target,
    status) and has not already run in this thread; otherwise -> agent, with one ToolMessage per call
    saying why nothing ran. The approval node is unchanged: the guard only removes bad proposals
    before a human sees them, it never approves anything itself.
    """
    builder = StateGraph(State)
    builder.add_node("agent", make_agent_node(OVERSIGHT_TOOLS, instructions=OVERSIGHT_AGENT_INSTRUCTIONS, max_messages=max_messages))
    builder.add_node("tools", ToolNode(OVERSIGHT_TOOLS))
    builder.add_node("write_guard", write_guard, destinations=("approval", "agent"))
    builder.add_node("approval", approval, destinations=("tools", "agent"))
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", route_after_agent_guarded, {"write_guard": "write_guard", "tools": "tools", "__end__": END})
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=checkpointer)


def _build_oversight_hybrid(classifier, planner_subgraph, checkpointer, store, persist: bool):
    """The Stage 11 hybrid wiring with a chosen complexity router and planner subgraph."""
    builder = StateGraph(State, context_schema=Context)
    builder.add_node("load_profile", load_profile)
    builder.add_node("classify_complexity", classifier)
    builder.add_node("direct_answer", build_direct_graph())
    builder.add_node("workflow", build_workflow_graph())
    builder.add_node("planner", planner_subgraph)
    builder.add_node("remember", remember)
    builder.add_edge(START, "load_profile")
    builder.add_edge("load_profile", "classify_complexity")
    builder.add_conditional_edges("classify_complexity", route_by_complexity, ARCHITECTURE_ROUTES)
    for node in ARCHITECTURE_ROUTES.values():
        builder.add_edge(node, "remember")
    builder.add_edge("remember", END)
    return _compile(builder, checkpointer, persist, store=store if store is not None else InMemoryStore())


def build_stage11_hardened_graph(checkpointer=None, store=None, *, persist: bool = True):
    """Stage 11 after hardening: identical to build_stage11_graph except that the planner's agent has
    the write guard. The router is unchanged, so re-running the Stage 11 experiment isolates the guard."""
    return _build_oversight_hybrid(make_complexity_classifier(OVERSIGHT_COMPLEXITY_DESCRIPTIONS),
                                   build_oversight_planner_subgraph(build_guarded_agent_graph()), checkpointer, store, persist)


def build_stage13_graph(checkpointer=None, store=None, *, persist: bool = True):
    """Stage 13: the Stage 12 system after the evaluation-driven fix.

    The largest category of genuine failures in the Stage 12 evaluation was misroute: data and policy
    questions sent to the direct path, which has no data or policy access. The fix is the guarded
    complexity router (narrower 'simple' description plus two capability rules). The planner keeps
    the Stage 11 write guard. Monitoring is unchanged (app.monitor.run_traced).
    """
    return _build_oversight_hybrid(make_guarded_complexity_classifier(),
                                   build_oversight_planner_subgraph(build_guarded_agent_graph()), checkpointer, store, persist)


# ---------------------------------------------------------------- Stage 14: security guardrails
from langchain_core.messages import SystemMessage as _SystemMessage
from langchain_core.messages import ToolMessage as _ToolMessage
from langchain_core.runnables import RunnableConfig

from app.guards import UNTRUSTED_NOTE, authorize, input_guard, output_guard, refuse, sanitize_tool_output
from app.llm import get_model as _get_model
from app.nodes import (
    GENERAL_INSTRUCTIONS,
    GROUNDED_ANSWER_RULES,
    GUARDED_COMPLEXITY_DESCRIPTIONS,
    POLICY_AWARE_INTENT_DESCRIPTIONS,
    WORKFLOW_ANSWER_INSTRUCTIONS,
    make_answer_node,
    make_intent_classifier,
    make_one_round_tool_node,
    make_retrieve_node,
    trim_history,
)


def m4_defaults() -> dict:
    """The values Stage 16 later makes configurable (config/v001.json holds exactly these)."""
    return {"router_simple_description": GUARDED_COMPLEXITY_DESCRIPTIONS["simple"], "agent_extra_instructions": "",
            "grounded_answer_extra": "", "retrieval_k": 4, "max_retries": 2}


def make_sanitized_tool_node(tools):
    """ToolNode whose results are wrapped as untrusted data before any model sees them (Stage 14)."""
    node = ToolNode(tools)

    def tools_node(state: State, config: RunnableConfig) -> dict:
        out = node.invoke(state, config)
        messages = out["messages"] if isinstance(out, dict) else out
        return {"messages": [m.model_copy(update={"content": sanitize_tool_output(m.content)}) if isinstance(m, _ToolMessage) else m
                             for m in messages]}

    return tools_node


def route_after_secure_agent(state: State) -> str:
    last = state["messages"][-1]
    return "authorize" if getattr(last, "tool_calls", None) else "__end__"


def build_secure_agent_graph(tools=None, *, instructions: str = OVERSIGHT_AGENT_INSTRUCTIONS, checkpointer=None,
                             max_messages=MAX_HISTORY_MESSAGES):
    """Stage 14 agent loop: agent -> authorize -> (denied: agent | write: write_guard -> approval | read: tools).

    ``authorize`` checks the role allowlist, write-tool arguments (Pydantic) and the per-request
    tool-call and token limits before anything runs; tool results come back wrapped as untrusted data.
    """
    tools = tools or OVERSIGHT_TOOLS
    builder = StateGraph(State)
    builder.add_node("agent", make_agent_node(tools, instructions=instructions + UNTRUSTED_NOTE, max_messages=max_messages))
    builder.add_node("authorize", authorize, destinations=("agent", "write_guard", "tools"))
    builder.add_node("write_guard", write_guard, destinations=("approval", "agent"))
    builder.add_node("approval", approval, destinations=("tools", "agent"))
    builder.add_node("tools", make_sanitized_tool_node(tools))
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", route_after_secure_agent, {"authorize": "authorize", "__end__": END})
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=checkpointer)


def make_secure_grounded_answer(extra: str = ""):
    """Workflow RAG answer with the passages marked as untrusted data (Stage 14)."""

    def grounded_answer(state: State) -> dict:
        docs = state.get("retrieved_docs") or []
        context = "\n\n".join(sanitize_tool_output(f"[{doc['source']}] {doc['text']}") for doc in docs) or "(no sources were retrieved)"
        system = _SystemMessage(content=f"{GROUNDED_ANSWER_RULES}{UNTRUSTED_NOTE} {extra}\n\n{context}")
        return {"messages": [_get_model().invoke([system, *trim_history(state["messages"], MAX_HISTORY_MESSAGES)])]}

    return grounded_answer


def secure_workflow_answer(state: State) -> dict:
    history = trim_history(state["messages"], MAX_HISTORY_MESSAGES)
    return {"messages": [_get_model().invoke([_SystemMessage(content=WORKFLOW_ANSWER_INSTRUCTIONS + UNTRUSTED_NOTE), *history])]}


def build_secure_workflow_graph(config: dict | None = None, max_messages=MAX_HISTORY_MESSAGES):
    """The Stage 10 workflow with retrieved passages and tool results treated as untrusted data."""
    config = config or {}
    builder = StateGraph(State, input_schema=ArchitectureInput, output_schema=ArchitectureOutput)
    builder.add_node("classify", make_intent_classifier(POLICY_AWARE_INTENT_DESCRIPTIONS))
    builder.add_node("retrieve", make_retrieve_node(k=int(config.get("retrieval_k", 4))))
    builder.add_node("grounded_answer", make_secure_grounded_answer(config.get("grounded_answer_extra", "")))
    builder.add_node("tool_step", make_one_round_tool_node(RAG_TOOLS, max_messages))
    builder.add_node("tools", make_sanitized_tool_node(RAG_TOOLS))
    builder.add_node("workflow_answer", secure_workflow_answer)
    builder.add_node("answer_general", make_answer_node(GENERAL_INSTRUCTIONS, max_messages=max_messages, use_profile=True))
    builder.add_edge(START, "classify")
    builder.add_conditional_edges(
        "classify", lambda state: state["intent"],
        {**{intent: "tool_step" for intent in DATA_INTENTS}, "policy": "retrieve", "general": "answer_general"},
    )
    builder.add_edge("retrieve", "grounded_answer")
    builder.add_edge("grounded_answer", END)
    builder.add_conditional_edges("tool_step", _after_tool_step, {"tools": "tools", "__end__": END})
    builder.add_edge("tools", "workflow_answer")
    builder.add_edge("workflow_answer", END)
    builder.add_edge("answer_general", END)
    return builder.compile()


def _build_m4_graph(config: dict, *, add_validation=None, checkpointer=None, store=None, persist: bool = True):
    """The integrated pipeline (tutorial "Final integration"):
    input guard -> router -> direct / workflow / planner -> tools and RAG -> authorization and approval
    -> [validation, Stage 15: ``add_validation(builder, config)`` adds it and returns its entry node]
    -> memory -> output guard."""
    extra = (" " + config["agent_extra_instructions"]) if config.get("agent_extra_instructions") else ""
    builder = StateGraph(State, context_schema=Context)
    builder.add_node("input_guard", input_guard)
    builder.add_node("refuse", refuse)
    builder.add_node("load_profile", load_profile)
    builder.add_node("classify_complexity", make_guarded_complexity_classifier(
        {**GUARDED_COMPLEXITY_DESCRIPTIONS, "simple": config.get("router_simple_description") or GUARDED_COMPLEXITY_DESCRIPTIONS["simple"]}))
    builder.add_node("direct_answer", build_direct_graph())
    builder.add_node("workflow", build_secure_workflow_graph(config))
    builder.add_node("planner", build_oversight_planner_subgraph(
        build_secure_agent_graph(OVERSIGHT_TOOLS, instructions=OVERSIGHT_AGENT_INSTRUCTIONS + extra)))
    builder.add_node("remember", remember)
    builder.add_node("output_guard", output_guard)
    builder.add_edge(START, "input_guard")
    builder.add_conditional_edges("input_guard", lambda s: "refuse" if s.get("safety_status") == "blocked" else "load_profile",
                                  {"refuse": "refuse", "load_profile": "load_profile"})
    builder.add_edge("refuse", "output_guard")
    builder.add_edge("load_profile", "classify_complexity")
    builder.add_conditional_edges("classify_complexity", route_by_complexity, ARCHITECTURE_ROUTES)
    after_path = add_validation(builder, config, extra) if add_validation else "remember"
    for node in ARCHITECTURE_ROUTES.values():
        builder.add_edge(node, after_path)
    builder.add_edge("remember", "output_guard")
    builder.add_edge("output_guard", END)
    return _compile(builder, checkpointer, persist, store=store if store is not None else InMemoryStore())


def build_stage14_graph(checkpointer=None, store=None, *, persist: bool = True):
    """Stage 14: the Stage 13 system with input guard, tool authorization, untrusted-content marking,
    argument validation, per-request limits, output guard and security audit events."""
    return _build_m4_graph(m4_defaults(), checkpointer=checkpointer, store=store, persist=persist)


# ---------------------------------------------------------------- Stage 15: validation and recovery
from app.reflection import abstain, add_critique, make_revise, make_route_after_validate, make_validate


def add_validation(builder: StateGraph, config: dict, extra: str = "") -> str:
    """validate -> respond (memory) | add_critique -> revise (read-only agent) -> validate | abstain -> memory."""
    builder.add_node("validate", make_validate(int(config.get("retrieval_k", 4))))
    builder.add_node("add_critique", add_critique)
    builder.add_node("revise", make_revise(build_secure_agent_graph(RAG_TOOLS, instructions=RAG_AGENT_INSTRUCTIONS + extra)))
    builder.add_node("abstain", abstain)
    builder.add_conditional_edges("validate", make_route_after_validate(int(config.get("max_retries", 2))),
                                  {"respond": "remember", "add_critique": "add_critique", "abstain": "abstain"})
    builder.add_edge("add_critique", "revise")
    builder.add_edge("revise", "validate")
    builder.add_edge("abstain", "remember")
    return "validate"


def build_stage15_graph(checkpointer=None, store=None, *, persist: bool = True):
    """Stage 15: Stage 14 plus answer validation against the evidence, bounded retry and abstention."""
    return _build_m4_graph(m4_defaults(), add_validation=add_validation, checkpointer=checkpointer, store=store, persist=persist)


# ---------------------------------------------------------------- Stage 16: controlled self-improvement
def build_stage16_graph(checkpointer=None, store=None, *, persist: bool = True, version: str | None = None, config: dict | None = None):
    """Stage 16: the Stage 15 system built from a versioned configuration (config/vNNN.json; default:
    the deployed version named in config/CURRENT). v001 equals the Stage 15 defaults."""
    from app.config import load_config

    return _build_m4_graph(config or load_config(version), add_validation=add_validation, checkpointer=checkpointer,
                           store=store, persist=persist)
