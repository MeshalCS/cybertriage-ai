# M1 Report: CyberTriage AI

**Milestone:** Tutorial Stages 1–5  
**Prepared:** 2026-10-15
**Project format:** Individual, per the user's confirmation of the instructor's latest instruction. M0/proposal cancelled per user's confirmation.

## Objective and problem

CyberTriage AI is a terminal-first investigation assistant for explaining and triaging cybersecurity alerts. Analysts need concise context, deterministic record retrieval, and bounded follow-up investigation. This M1 implementation uses a local synthetic corpus only; it does not connect to operational security infrastructure.

## Use case and architecture

An analyst can ask about an alert ID, severity, alert counts, a host, or a multi-step investigation. One progressively developed LangGraph application demonstrates the tutorial sequence: a single LLM node; a fixed analyze/generate/review workflow; a Pydantic intent router; a one-round tool workflow; and a handwritten ReAct loop. The Stage 5 comparison uses LangChain `create_agent` without replacing the handwritten graph. Stage-specific builders preserve earlier architectures for comparison.

## Technology and dataset

The installed environment uses Python 3.10.0, LangGraph 1.2.12, LangChain 1.4.2, LangChain Core 1.6.5, LangChain OpenAI 1.6.6, Pydantic 2.14.1, pytest 9.1.1, python-dotenv 1.2.4, and langgraph-checkpoint-sqlite 3.1.1. Dependencies are pinned in `requirements.txt`; model creation is lazy and uses `OPENAI_MODEL`/`OPENAI_API_KEY` from the environment.

`data/alerts.json` has 20 clearly labeled synthetic alerts and Pydantic validation. The fixture covers eight categories and four severity levels (critical 4, high 8, medium 5, low 3), multiple statuses and hosts, documentation-reserved IP ranges, and shared indicators for deterministic relationship tests. These records are fabricated training examples, not SOC data.

## Stage implementations and evidence

| Stage | Implemented architecture | Deterministic evidence | Live experiment |
|---|---|---|---|
| 1 | `START → model → END`; `add_messages` preserves conversation messages | 2 passing tests; generated diagram; five-question bank and separate-run memory case | Blocked: no API key; no response or memory observation claimed |
| 2 | `analyze → generate → review`; state carries analysis, draft, and model usage | 2 passing tests for state propagation and streamed order | Blocked: same ten inputs/rubric are ready; no answer scores, latency, or tokens measured |
| 3 | Pydantic-constrained five-intent classifier and conditional answer nodes | 6 passing tests cover all branches and reject an invalid intent | Blocked: 20 labels are assistant-drafted pending student confirmation; accuracy and confusion matrix are unmeasured |
| 4 | Three dataset tools, `ToolNode`, `tools_condition`, one tool round then final answer | 5 passing tests cover schema, tool outputs/errors, `ToolMessage`, and one-round path | Blocked: no live tool selection or multi-step result |
| 5 | Handwritten bounded ReAct loop plus `create_agent` comparison; five read-only tools | 4 passing tests cover two sequential tool rounds, recursion failure, tools, and prebuilt graph compilation | Blocked: ten requests compare Stage 4, handwritten Stage 5, and `create_agent`; no live success, call-count, latency, token, or unnecessary-call results |

The Stage 4/5 architectural distinction is tested: Stage 4 routes tool output to a final-answer node and ends; Stage 5 returns tool observations to the agent. A controlled fake, not an accidental live loop, exercises recursion exhaustion.

## Comparison, tests, and experimental status

The full command `python -m pytest -v` completed with **29 passed, 0 failed**. These tests use fake models or structural graph checks and are not live API tests. `tests/test_experiment_runners.py` verifies orchestration for each stage without live calls. `scripts/run_experiments.py` writes timestamped raw JSON results and Markdown comparison/confusion tables when credentials are configured, preserves token metadata where exposed, and leaves subjective correctness/quality fields for student review. `scripts/validate_m1.py` validates offline artifacts and runs the suite.

No live model experiments were completed because `OPENAI_API_KEY` is not configured. Therefore this report makes no claims about model accuracy, response quality, routing accuracy, tool-selection success, token totals, live latency, or unnecessary tool use. Stage 3 labels also need student confirmation before they can be treated as manually annotated.

## Limitations and lessons

Stage 1–3 cannot ground private alert facts; Stage 4 cannot make a second tool decision after seeing its first observation; Stage 5 can perform sequential calls but is limited by its recursion budget. No short-term memory, RAG, security controls, observability, or external infrastructure are included in this M1 scope. The review node can critique wording but cannot independently verify data it never receives.

The staged tests demonstrate architecture and deterministic data behavior, while live evaluation is a separate evidence gate. A valid graph does not establish that a live model routes or answers correctly.

## Future work

If the course continues these capabilities beyond M1, next steps are conversation memory and evidence-grounded retrieval; planning/architecture selection; oversight and tracing; then security testing and controlled response validation. Any operational integration would require separate approval, access controls, privacy review, and real evaluation data authorization.

## AI assistance and references

See `notes/ai_usage_disclosure.md`. The student must review this report, confirm labels and reflections, and be able to explain the submitted implementation.

References:
- [Official stage-by-stage tutorial](https://github.com/aniskoubaa/agentic_workflow_tutorial/blob/main/tutorial/index.html)
- [MAI 580 project instructions](https://github.com/aniskoubaa/mai580_agentic_ai/blob/main/project/README.md)
- [MAI 580 project rubric](https://github.com/aniskoubaa/mai580_agentic_ai/blob/main/project/rubric.md)
- [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)
- [LangChain tools](https://docs.langchain.com/oss/python/langchain/tools)
- [LangChain agents](https://docs.langchain.com/oss/python/langchain/agents)

The instructor video could not be reliably accessed or transcribed during this work and has not been watched; see `notes/requirements_audit.md`.
