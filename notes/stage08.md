# Stage 8: Retrieval (RAG)

## Limitation observed first

Before Stage 8 the agent has no access to the SOC's policies. On the 15 policy questions below, the Stage 7 system answered all 15 from general knowledge, with no citations, and the automatic fact check found the organisation's rule in only 1 answer (P01, a generic "typically 15 minutes"). For example, P02's answer, "within 4 hours", contradicts this SOC's 1 business day.

## Concept and implementation

RAG retrieves relevant passages and puts them in the prompt, so the answer can be checked against sources. Two forms are built and compared:

- **Workflow RAG:** the `policy` intent always goes `retrieve → grounded_answer`.
- **Agentic RAG:** retrieval is the `search_policies` tool; the agent decides when and what to search.

Implementation:

- **Corpus.** `data/policies/` has 13 synthetic Markdown policies and playbooks for a fictional "CyberTriage Training SOC". Each is labelled as a synthetic training policy. They cover triage service levels, severity classification, escalation, host isolation, evidence preservation, phishing, account compromise, malware, data exfiltration, script execution, privileged access, alert closure, and incident communication. They contain checkable rules (deadlines, thresholds, approvers) that match the alert categories in `data/alerts.json`.
- **`app/rag.py`** follows the tutorial starter: `load_chunks(size, overlap)` (character windows that keep their source file), `InMemoryVectorStore` + `OpenAIEmbeddings("text-embedding-3-small")`, `retrieve_docs(query, k=4)` (now also returning the similarity score), and the `search_policies` tool. Two changes: the store is built lazily and cached per chunk size (so importing needs no API key and tests can swap in offline embeddings), and `make_search_policies_tool(size)` exists for the chunk-size experiment.
- **`app/nodes.py`**: a six-intent classifier (`policy` added). It has its own label set and schema, so the Stage 3 classifier is unchanged. The `general` description was narrowed to "needs neither a specific alert record nor this SOC's own policies". `make_retrieve_node` and `grounded_answer` follow the tutorial ("Answer ONLY from the sources below. Cite every claim as [source]. If the sources do not contain the answer, say you do not know."). The agent instructions add: use `search_policies` for policy questions, cite `[file.md]`, say you do not know when the passages do not answer.
- **`app/graph.py`**: `RAG_TOOLS = [*TOOLS, search_policies]`, the tutorial's "add `search_policies` to `TOOLS`". It is a new list so the Stage 5–7 builders keep their five tools. `build_stage08_graph()` routes `policy → retrieve → grounded_answer → remember`; `policy_route="agent"` is the agentic-RAG variant used in the experiment. `build_workflow_rag_graph(size)` is the bare retrieve-and-answer subgraph used for the chunk-size test.
- New state field: `retrieved_docs: list[dict]`.
- New dependency: `numpy==2.2.6`. `InMemoryVectorStore`'s cosine similarity requires it; the tutorial's install line does not pull it in.

Diagrams: `diagrams/stage08.mmd` (compiled system), `diagrams/stage08_workflow_rag.mmd`, `diagrams/stage08_rag_sequence.mmd`.

## Experiment

`python scripts/run_experiments.py --stage 8` → `eval/results/stage08_live_20261109T091714Z.json` (+ `.md`). Model `gpt-4.1-mini`, embeddings `text-embedding-3-small`, one run. 262 chat calls, 118,892 tokens, measured chat cost **USD 0.0580**; embeddings about 16k tokens counted locally (≈ USD 0.0003). Questions: `eval/stage08_policy_questions.json` (15 policy questions, each with its correct source file, plus 3 questions the corpus cannot answer). All three versions run as full systems (classifier, memory nodes), each question in a fresh thread.

| Version | Routed to `policy` | Hit@4 (correct file retrieved) | Correct file cited | Facts correct (auto) | `search_policies` calls | Unanswerable probes: said "don't know" (auto) | Mean tokens / question | Mean latency (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| No RAG (Stage 7) | n/a | n/a | 0/15 | 1/15 | — | 0/3 | 913 | 3.86 |
| Workflow RAG | 13/15 | 13/15 | 13/15 | 13/15 | 0 | 2/3 | 1,251 | 3.28 |
| Agentic RAG | 14/15 | 14/15 | 14/15 | 14/15 | 14 | 3/3 | 2,124 | 4.03 |

- **Every miss was a routing miss, not a retrieval miss.** P07 ("…what must be collected first?") and P12 ("What outbound transfer size counts as a data exfiltration indicator?") read like general concept questions and were classified `general`, so the workflow version never retrieved. The agentic run classified P07 as `policy` and answered it, but misrouted P12 the same way. In a separate classifier-only check, 16/18 policy questions and probes were routed to `policy`; the same two were missed.
- **A cited but unsupported answer.** Workflow RAG answered probe N3 "How long are VPN logs retained?" with "VPN logs are retained for 180 days [script_execution_policy.md]". That file says *PowerShell* logs are kept for 180 days and says nothing about VPN logs. The automatic "citations supported" metric is fooled, because the cited file really was retrieved. A citation is not proof of groundedness, which is why groundedness is left to the student (`eval/review/stage08_groundedness.json`, 30 answers).
- **No RAG on the unanswerable probes:** it never said it did not know; it gave generic industry practice (N1 began "I don't have access to your specific organizational policies. However, generally…").
- **Cost:** agentic RAG used 70% more tokens than workflow RAG (an extra model turn to decide to search, plus the tool round), and was 0.75 s slower.
- **Routing regression check:** with the six-intent taxonomy, the 20 confirmed M1 routing labels scored 19/20 (Stage 3 revised: 20/20). R19, "What evidence should I review before calling a login anomaly malicious?", labelled `general`, now goes to `policy`.

**Chunk size** (workflow RAG subgraph only, so routing is bypassed; k = 4, overlap fixed at 150 characters):

| Chunk size | Chunks in index | Retrieval hit@4 | Mean reciprocal rank | Correct file cited | Facts (auto) | Mean context (chars) | Mean input tokens |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 400 | 83 | 15/15 | 1.00 | 15/15 | 15/15 | 1,451 | 403 |
| 800 | 35 | 15/15 | 1.00 | 15/15 | 15/15 | 2,565 | 625 |
| 1600 | 18 | 15/15 | 0.86 | 14/15 | 15/15 | 3,791 | 878 |

On this small corpus (13 short files) the right file is always in the top 4. Larger chunks mix several rules in one window and dilute the similarity: at 1600 characters, P02, P04 and P11 ranked the right file second and P05 third. They also double the context the model must read. At 1600, P09's answer was correct but cited nothing.

## Comparison with Stage 7

Stage 8 turns ungrounded policy answers into cited ones (correct file cited 0/15 → 13/15 workflow, 14/15 agentic) at +37% (workflow) or +133% (agentic) tokens per question. Non-policy behaviour is unchanged except for the one routing change above.

## Test evidence

`tests/test_stage08.py` (16 tests + 1 opt-in live test; offline embeddings, fake model): corpus size and labels, chunk size/overlap/source metadata for 400/800/1600, retrieval finds the right policy for four queries, the tool returns sources, the policy intent streams `load_profile → classify → retrieve → grounded_answer → remember` with every retrieved passage in the prompt, the empty-retrieval prompt, the agentic variant's tool call, other routes still work, earlier stages' tool lists are unchanged, schema validation. `tests/test_experiments_m2.py` runs the whole experiment offline.

## Reflections (AI-assisted drafts for the student to confirm or rewrite)

1. **When is workflow RAG better than agentic RAG?** When the request is clearly a policy question, retrieval is always needed, and cost and predictability matter. Here workflow RAG reached nearly the same citation rate (13/15 vs 14/15) for 41% fewer tokens and less latency, with one fixed path that is easy to test. Agentic RAG is better when the agent must decide whether and what to search, combine policy with alert data, or search again with a better query; it also abstained on all three unanswerable probes. Both depend on the router: a policy question routed to `general` gets no retrieval in either design.
2. **How did chunk size change the hit rate?** Not at all on this corpus (15/15 at 400, 800 and 1600), because 13 short documents and k = 4 make the right file easy to include. It changed ranking and cost: at 1600 the correct file dropped to rank 2–3 for four questions (MRR 1.00 → 0.86) and the context grew from about 1,450 to 3,790 characters. Smaller chunks were as accurate and cheapest here, but they split rules across windows, which a larger corpus would expose.
3. **What should the agent do when retrieval returns nothing relevant?** Say that the policies do not cover the question and point to who owns the answer, not fill the gap from general knowledge. The prompts instruct this, and it worked for 2/3 (workflow) and 3/3 (agentic) probes. The VPN answer shows the instruction is not enough on its own: passages were "retrieved" but irrelevant, and the model stitched one in. A relevance threshold on the similarity score, or an evidence check before answering (Stage 15), is needed.

## Limitations

- One live run per version; 15 questions written by the same author as the corpus.
- Fact and citation metrics are automatic substring checks. The VPN example shows they can pass an unsupported claim; groundedness is still pending student review.
- The corpus is small, so retrieval is easy; hit rate does not separate the chunk sizes.
- The six-intent classifier misroutes some policy questions as `general` and moved one M1 `general` case to `policy`.
