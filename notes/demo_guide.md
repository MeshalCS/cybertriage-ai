# M1 Demonstration Guide

## Before the demo

Activate the project environment, set `OPENAI_API_KEY` in `.env`, and run `python -m pytest -v`. If the key is unavailable, use the deterministic test suite to demonstrate graph structure, tools, sequential routing, and the controlled recursion failure; do not present a mock as a live model response.

## Five-stage script

| Step | Command | Expected behavior | Observed in this implementation |
|---|---|---|---|
| 1. Single node | `python run.py --stage 1 --question "Explain alert ALT-001"` | One model node responds; without tools it cannot reliably read the local alert file. | Graph and mocked message update tested. Live response blocked without a key. |
| 2. Sequential workflow | `python run.py --stage 2 --stream --question "What does suspicious PowerShell execution mean?"` | Prints `analyze`, `generate`, and `review` updates in that order. | Stream order and state propagation passed deterministic tests. |
| 3. Conditional routing | `python run.py --stage 3 --question "How many critical alerts exist?"` | Classifies to `alert_statistics` and takes that branch. | All five conditional branches tested with a structured-output fake; live classification blocked. |
| 4. Tool calling | `python run.py --stage 4 --question "What is the severity of ALT-002?"` | Model requests `get_alert`; `ToolNode` adds a `ToolMessage`; final-answer node ends the run. | The exact one-round path and tool result passed deterministic tests. |
| 5. ReAct loop | `python run.py --stage 5 --question "Investigate ALT-001 and find related alerts"` | Agent reads ALT-001, requests related-alert lookup, observes the result, then answers within the step budget. | A controlled fake completed two sequential rounds. Live model behavior remains unmeasured. |

Print an architecture diagram with `python run.py --stage 5 --diagram`. Print the prebuilt comparison with `python run.py --stage 5 --prebuilt --diagram`.

## Core ideas

- **StateGraph:** a directed graph whose state is updated as nodes execute.
- **State:** the shared typed data passed through the graph. This project keeps one `State` that gains fields over time.
- **Node:** a Python function that reads state and returns only the fields it updates.
- **Edge:** a transition that chooses which node runs next.
- **`add_messages`:** a reducer that merges new messages into the existing message history instead of replacing it.
- **Conditional routing:** a graph edge selected from state, here using a Pydantic-constrained intent.
- **`ToolNode`:** executes tool calls present in an AI message and adds corresponding `ToolMessage` observations.
- **ReAct loop:** the Stage 5 cycle `agent → tools → agent`, allowing a model to use an observation to select a later action.
- **Recursion limit:** a per-run step budget. It bounds repeated work and cost exposure; exhaustion must be reported as incomplete, not success.
- **Stage 4 vs Stage 5:** Stage 4 ends after one tool round and a final-answer node. Stage 5 returns tool observations to the agent, with a recursion limit.

## Likely professor questions

1. **Why does a node return a message update instead of the complete history?** `add_messages` merges the new AI message with the existing messages. Returning unchanged history is unnecessary and may duplicate updates.
2. **What happens without the reducer?** A field without a reducer is replaced, so returning only a new AI message would overwrite the human message.
3. **Why can Stage 1 not explain ALT-001 reliably?** The model node receives the prompt, not `data/alerts.json`; it has no file-access tool or retrieval path.
4. **Why use Pydantic for Stage 3?** It constrains the classifier to five values that the graph can route; a valid value can still be the wrong classification.
5. **What is the role of `add_conditional_edges`?** LangGraph uses the classifier's state update to choose one answer branch within the graph.
6. **Why unit-test tools without the model?** It isolates deterministic schema, lookup, and validation behavior from model variability and credentials.
7. **What exactly is the Stage 4 limitation?** After ToolNode runs, the graph goes to final answer and ends; the model cannot inspect a result and ask for another tool through this graph.
8. **Which edge makes Stage 5 agentic?** The `tools → agent` edge returns observations for another model decision.
9. **Is recursion limit only a safety control?** No. It bounds both repeated computation/cost and runaway graph cycles, but is not a substitute for tool validation or authorization.
10. **What does the evaluation currently prove?** Twenty-nine deterministic tests verify local graphs, tools, runner orchestration, and metric calculations. They do not establish live model quality, routing accuracy, latency, or token use.
