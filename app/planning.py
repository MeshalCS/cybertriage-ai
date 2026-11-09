"""Planner, executor and replanner (Stage 9+).

Follows the tutorial starter. Domain wording is adapted to SOC investigations, and four
guards are added (each covered by tests/test_stage09.py):

* the planner resets ``past_steps`` with ``Overwrite([])``: the field uses the
  ``operator.add`` reducer, so in a checkpointed thread a second planning request would
  otherwise see the first request's completed steps;
* the executor gives the ReAct agent the original request and earlier results, so a step
  such as "find alerts on that host" can use what step 1 found;
* the replanner stops after ``MAX_EXECUTED_STEPS`` executed steps, so a replanner that
  never says "done" cannot loop until the recursion limit;
* "not done" with no remaining steps, or "done" without an answer, still ends with an answer.
"""
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.errors import GraphRecursionError
from langgraph.types import Overwrite
from pydantic import BaseModel, Field

from app.llm import get_model
from app.monitor import emit

MAX_PLAN_STEPS = 6
MAX_EXECUTED_STEPS = 8
STEP_RESULT_CHARS = 1200
EXECUTOR_RECURSION_LIMIT = 12


class Plan(BaseModel):
    steps: list[str] = Field(description="Ordered, concrete steps. Each step is one sub-task.")


class Decision(BaseModel):
    done: bool
    final_answer: str | None = None
    remaining_steps: list[str] = []


def _request(state) -> str:
    for message in reversed(state["messages"]):
        if isinstance(message, HumanMessage):
            return message.content
    return ""


def _completed(state) -> str:
    steps = state.get("past_steps") or []
    if not steps:
        return "(none yet)"
    return "\n".join(f"{index}. {step}\n   result: {result[:STEP_RESULT_CHARS]}" for index, (step, result) in enumerate(steps, 1))


def planner(state) -> dict:
    plan = get_model().with_structured_output(Plan).invoke(
        [
            SystemMessage(
                content=(
                    f"Break the analyst's request into at most {MAX_PLAN_STEPS} steps. Each step must be one "
                    "concrete sub-task that can be done with the SOC's read-only alert tools or its policy "
                    "search, and must name the alert IDs, hosts or policy topics it needs. Do not answer the request."
                )
            ),
            HumanMessage(content=_request(state)),
        ]
    )
    steps = [step.strip() for step in plan.steps if step and step.strip()][:MAX_PLAN_STEPS]
    emit("plan_created", steps=len(steps or [None]))
    return {"plan": steps or [_request(state)], "past_steps": Overwrite([])}


def make_executor(react_graph, recursion_limit: int = EXECUTOR_RECURSION_LIMIT, *, collect_approvals: bool = False):
    """Return a node that runs the first planned step with the ReAct agent.

    ``collect_approvals=True`` (Stage 11) also returns the approval decisions made inside the
    agent graph, so they reach the top-level state.
    """

    def executor(state) -> dict:
        step = state["plan"][0]
        prompt = (
            f"Original request: {_request(state)}\n"
            f"Completed steps and their results:\n{_completed(state)}\n\n"
            f"Current step: {step}\n"
            "Do only the current step, using the tools as needed, and report its result with the evidence."
        )
        try:
            out = react_graph.invoke({"messages": [HumanMessage(content=prompt)]}, {"recursion_limit": recursion_limit})
            result = out["messages"][-1].content or "(no text result)"
        except GraphRecursionError:
            result, out = "Step stopped at the step budget; its result is incomplete.", {}
        emit("step_executed", step=step[:160], budget_exhausted=result.startswith("Step stopped at the step budget"))
        update = {"past_steps": [(step, result)]}
        if collect_approvals:
            update["approvals"] = list(out.get("approvals") or [])
        return update

    return executor


def replanner(state) -> dict:
    decision = get_model().with_structured_output(Decision).invoke(
        [
            SystemMessage(
                content=(
                    "You check progress on an analyst's request. If the request is fully answered, set "
                    "done=true and write final_answer from the completed steps' results only, covering every "
                    "part of the request. Otherwise set done=false and list ONLY the remaining steps."
                )
            ),
            HumanMessage(
                content=f"Original request: {_request(state)}\nPlan: {state.get('plan', [])}\nCompleted:\n{_completed(state)}"
            ),
        ]
    )
    executed = len(state.get("past_steps") or [])
    remaining = [step.strip() for step in decision.remaining_steps if step and step.strip()]
    if decision.done or not remaining or executed >= MAX_EXECUTED_STEPS:
        answer = decision.final_answer if decision.done and decision.final_answer else _fallback_answer(state, executed)
        reason = "step_cap" if executed >= MAX_EXECUTED_STEPS and not decision.done else ("done" if decision.done else "no_remaining_steps")
        emit("plan_finished", executed=executed, reason=reason)
        return {"plan": [], "messages": [AIMessage(content=answer)]}
    emit("replan", executed=executed, remaining=len(remaining))
    return {"plan": remaining}


def _fallback_answer(state, executed: int) -> str:
    reason = (
        f"The plan was stopped after {executed} executed steps (limit {MAX_EXECUTED_STEPS})."
        if executed >= MAX_EXECUTED_STEPS
        else "The planner did not produce a final answer."
    )
    return f"{reason} Results of the completed steps:\n{_completed(state)}"


def should_continue(state) -> str:
    return "executor" if state["plan"] else "__end__"
