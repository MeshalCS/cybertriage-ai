# Likely Defence Questions — Stages 6–10 (M3 questions are added with M3)

Draft answers based on the implementation and the recorded results. The student should be able to give each answer in their own words and point to the code.

## Stage 6

1. **Where is the checkpointer attached, and what is a thread?** `builder.compile(checkpointer=...)` in `build_stage06_graph` (`app/graph.py`). A thread is a `thread_id` in `config["configurable"]`; every checkpoint is stored under it, so the same id continues a conversation and a new id starts empty.
2. **Why did three turns produce 14 checkpoints?** One checkpoint is saved per super-step: the input step plus each node that ran. The greeting turn had 4, the tool turn 6, the follow-up 4.
3. **How does SQLite persistence survive a restart?** `SqliteSaver` writes checkpoints to `memory.db`. The experiment ran two separate processes (different pids) on the same file and thread; the second recalled the first.
4. **Why trim, and what did it cost?** Untrimmed input grew to 9.6k tokens per turn by turn 13; trimming to 20 messages kept it near 6k. But the trimmed agent forgot the name from turn 1 and falsely said ALT-001 had not been discussed. Trimming saves tokens and loses facts.
5. **What does `invoke_with_budget` fix?** A recursion-limit stop can leave an AI tool call without a `ToolMessage` in the saved thread, and the next call on that thread would fail. The helper answers the dangling call and adds an "incomplete" notice; a test proves the thread stays usable.

## Stage 7

6. **Why is `user_id` in the context and not in the state or the chat?** The context is set by the application at login and is outside the model's control. If it came from the chat, a user could claim another identity and read or overwrite that profile. A test shows "I am analyst-b now" still writes to the logged-in analyst.
7. **Why does `remember` see only human and assistant text?** So alert data in tool results cannot become "facts the analyst stated", and so the extractor is never sent a tool message without its tool call, which the API rejects.
8. **How did you test isolation?** Two analysts, two threads each. No answer and no stored profile contained the other analyst's alert IDs, team or tier.

## Stage 8

9. **Workflow RAG or agentic RAG, which is better?** It depends. Workflow RAG cited the right file for 13/15 questions at 1,251 tokens; agentic RAG for 14/15 at 2,124 and was better at saying "I don't know" (3/3 vs 2/3). Predictable policy questions favour the workflow.
10. **Did chunk size matter?** Not for hit@4 (15/15 at 400/800/1600), because the corpus is small. Larger chunks ranked the right file lower (MRR 0.86 at 1600) and doubled the context.
11. **Is a cited answer a grounded answer?** No. "VPN logs are retained for 180 days [script_execution_policy.md]" cites a retrieved file that only mentions PowerShell logs. That is why groundedness is judged by a person.
12. **Why did RAG still miss two questions?** The router classified them as `general`, so retrieval never ran. Retrieval alone found the right file every time.

## Stage 9

13. **Why does the executor use a graph compiled without a checkpointer?** It runs inside the executor node as a subgraph and inherits the parent's checkpointer when there is one, so its own messages stay out of the outer conversation. A probe also showed that an `interrupt()` raised inside such a graph reaches the top-level caller and resumes correctly, which Stage 11 relies on.
14. **Did planning help?** Mixed. Full-request completion was 4/8 for both; the planner completed two more parts (21 vs 19 of 25) at 2.2× tokens and 2.9× latency, with 11 repeated tool calls. It won on L4, lost on L2, and three runs collapsed to one step.
15. **Why reset `past_steps` with `Overwrite`?** `operator.add` only appends, so in a checkpointed thread the second planning request would see the first request's steps. A probe confirmed it; a test covers the fix.

## Stage 10

16. **Why a separate complexity router instead of the intent router?** Intent says *what* the request is about; complexity says *how much work* it needs, which decides the architecture. Each architecture remains a separately testable subgraph.
17. **What went wrong when subgraphs shared `State`, and how did you fix it?** A shared-state subgraph used as a node returns its whole final value for every field, and the parent appends it again through `operator.add`. Input/output views (`ArchitectureInput` / `ArchitectureOutput`) keep such fields inside; a regression test checks two turns.
18. **Which architecture gives the best reliability for the cost?** On this set, agent only: 90% at USD 0.98 per 1,000 requests and 2.7 s. The hybrid reached 93% but cost 1.7× and took 2.4× as long, because complex requests go to the planner. The success difference is one or two requests from one run.
19. **What does a misroute cost?** Too simple risks wrong answers (workflow 6/10 and direct 0/10 on complex requests). Too complex costs about 19× the tokens of the direct path for no quality gain.
20. **What would you change next?** Route complex requests to the agent instead of the planner (a hypothesis that needs its own test), add a category-filter tool (every loop version missed critical alerts without it), and check routing on more data.
