"""Stage 8 experiment: no RAG vs workflow RAG vs agentic RAG, and the effect of chunk size."""
import json
from pathlib import Path

from langchain_core.messages import ToolMessage
from langgraph.graph import END, START, StateGraph

from app.graph import build_stage07_graph, build_stage08_graph, build_workflow_rag_graph
from app.nodes import POLICY_AWARE_INTENT_DESCRIPTIONS, make_intent_classifier
from app.rag import POLICY_DIR, load_chunks, retrieve_docs
from app.state import Context, State
from scripts.experiments.common import (
    ROOT,
    append_ledger,
    cited_sources,
    fact_checks,
    measured_invoke,
    persist_live,
    read_json,
    strip_private,
    sum_usage,
    table,
    utc_stamp,
)

INPUTS = "eval/stage08_policy_questions.json"
REVIEW_DIR = ROOT / "eval" / "review"
CORPUS = {path.name for path in POLICY_DIR.glob("*.md")}


def abstained(answer: str | None, markers: list[str]) -> bool:
    lowered = (answer or "").lower()
    return any(marker in lowered for marker in markers)


def search_results(new_messages: list) -> list[list[str]]:
    """Sources returned by each search_policies call in this turn."""
    calls = {
        call["id"]
        for message in new_messages
        for call in getattr(message, "tool_calls", [])
        if call["name"] == "search_policies"
    }
    results = []
    for message in new_messages:
        if isinstance(message, ToolMessage) and message.tool_call_id in calls:
            try:
                results.append([hit["source"] for hit in json.loads(message.content)])
            except (json.JSONDecodeError, TypeError, KeyError):
                results.append([])
    return results


def score_row(version: str, case: dict, row: dict, new_messages: list, markers: list[str]) -> dict:
    result = row["_result"]
    retrieved, searches = [], []
    if version == "workflow_rag" and row["intent"] == "policy":
        retrieved = [doc["source"] for doc in result.get("retrieved_docs") or []]
    if version in {"workflow_rag", "agentic_rag"}:
        searches = search_results(new_messages)
        for sources in searches:
            retrieved += [source for source in sources if source not in retrieved]
    cited = cited_sources(row["answer"])
    expected = case.get("source")
    return {
        "version": version,
        "id": case["id"],
        **strip_private(row),
        "expected_source": expected,
        "retrieved_sources": retrieved,
        "search_policies_calls": len(searches),
        "hit_at_4": (expected in retrieved) if expected and version != "no_rag" else None,
        "cited_sources": cited,
        "expected_source_cited": (expected in cited) if expected else None,
        "citations_supported": (all(source in retrieved for source in cited) if cited else None),
        "cited_files_exist": all(source in CORPUS for source in cited) if cited else None,
        "facts": fact_checks(row["answer"], case.get("facts", {})),
        "facts_all": all(fact_checks(row["answer"], case.get("facts", {})).values()) if case.get("facts") else None,
        "abstained_heuristic": abstained(row["answer"], markers),
        "groundedness": None,
    }


def run_versions(data: dict, run_id: str) -> list[dict]:
    builders = {
        "no_rag": lambda: build_stage07_graph(),
        "workflow_rag": lambda: build_stage08_graph(),
        "agentic_rag": lambda: build_stage08_graph(policy_route="agent"),
    }
    rows = []
    cases = data["questions"] + data["no_answer_probes"]
    for version, builder in builders.items():
        graph = builder()
        for case in cases:
            config = {"configurable": {"thread_id": f"s8-{run_id}-{version}-{case['id']}"}}
            row = measured_invoke(graph, case["question"], config, context=Context(user_id="eval-stage08"))
            new_messages = row["_result"].get("messages", [])[0:]  # fresh thread: all messages are this turn
            rows.append(score_row(version, case, row, new_messages, data["abstention_markers"]))
    return rows


def run_chunk_sizes(data: dict) -> tuple[dict, list[dict]]:
    retrieval = {}
    for size in data["chunk_sizes"]:
        per_question = []
        for case in data["questions"]:
            hits = retrieve_docs(case["question"], k=data["k"], size=size)
            sources = [hit["source"] for hit in hits]
            rank = sources.index(case["source"]) + 1 if case["source"] in sources else None
            per_question.append({"id": case["id"], "sources": sources, "rank": rank, "scores": [hit["score"] for hit in hits]})
        hits = [item["rank"] is not None for item in per_question]
        retrieval[str(size)] = {
            "chunks_in_index": len(load_chunks(size=size, overlap=data["overlap"])),
            "hit_rate_at_4": sum(hits) / len(hits),
            "hits": sum(hits),
            "mean_reciprocal_rank": round(sum(1 / item["rank"] for item in per_question if item["rank"]) / len(per_question), 4),
            "per_question": per_question,
        }
    answers = []
    for size in data["chunk_sizes"]:
        graph = build_workflow_rag_graph(size)
        for case in data["questions"]:
            row = measured_invoke(graph, case["question"], {})
            sources = [doc["source"] for doc in row["_result"].get("retrieved_docs") or []]
            cited = cited_sources(row["answer"])
            answers.append({
                "chunk_size": size,
                "id": case["id"],
                **strip_private(row),
                "retrieved_sources": sources,
                "hit_at_4": case["source"] in sources,
                "cited_sources": cited,
                "expected_source_cited": case["source"] in cited,
                "facts_all": all(fact_checks(row["answer"], case["facts"]).values()),
                "context_characters": sum(len(doc["text"]) for doc in row["_result"].get("retrieved_docs") or []),
            })
    return retrieval, answers


def run_routing(data: dict) -> dict:
    builder = StateGraph(State)
    builder.add_node("classify", make_intent_classifier(POLICY_AWARE_INTENT_DESCRIPTIONS))
    builder.add_edge(START, "classify")
    builder.add_edge("classify", END)
    graph = builder.compile()
    policy_rows = []
    for case in data["questions"] + data["no_answer_probes"]:
        row = measured_invoke(graph, case["question"], {})
        policy_rows.append({"id": case["id"], "predicted": row["intent"], "usage": row["usage"]})
    regression_rows = []
    for line in (ROOT / "eval" / "routing.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        case = json.loads(line)
        row = measured_invoke(graph, case["input"], {})
        regression_rows.append({"case_id": case["case_id"], "expected": case["expected_intent"], "predicted": row["intent"], "usage": row["usage"]})
    return {
        "policy_questions_routed_to_policy": sum(row["predicted"] == "policy" for row in policy_rows),
        "policy_questions_total": len(policy_rows),
        "policy_rows": policy_rows,
        "m1_routing_set_accuracy": sum(row["expected"] == row["predicted"] for row in regression_rows) / len(regression_rows),
        "m1_routing_set_changes": [row for row in regression_rows if row["expected"] != row["predicted"]],
        "regression_rows": regression_rows,
    }


def embedding_token_estimate(data: dict, query_count: int) -> dict:
    """Embedding usage is not reported through LangChain; count it locally with tiktoken."""
    import tiktoken

    encoding = tiktoken.get_encoding("cl100k_base")
    corpus = sum(len(encoding.encode(doc.page_content)) for size in data["chunk_sizes"] for doc in load_chunks(size=size, overlap=data["overlap"]))
    queries = sum(len(encoding.encode(case["question"])) for case in data["questions"]) * query_count
    tokens = corpus + queries
    return {"counted_locally_with": "tiktoken cl100k_base", "approximate": True,
            "note": "corpus chunks per chunk size + an approximate number of query embeddings",
            "tokens": tokens, "cost_usd": round(tokens * 0.02 / 1e6, 6)}


def summarise(rows, versions=("no_rag", "workflow_rag", "agentic_rag")) -> dict:
    summary = {}
    for version in versions:
        answered = [row for row in rows if row["version"] == version and row["expected_source"]]
        probes = [row for row in rows if row["version"] == version and not row["expected_source"]]
        def rate(key):
            values = [row[key] for row in answered if row[key] is not None]
            return round(sum(values) / len(values), 3) if values else None
        usage = sum_usage(answered)
        summary[version] = {
            "questions": len(answered),
            "routed_to_policy": sum(row["intent"] == "policy" for row in answered),
            "hit_rate_at_4": rate("hit_at_4"),
            "expected_source_cited_rate": rate("expected_source_cited"),
            "answers_with_citations": sum(bool(row["cited_sources"]) for row in answered),
            "citations_supported_rate": rate("citations_supported"),
            "facts_all_rate": rate("facts_all"),
            "search_policies_calls": sum(row["search_policies_calls"] for row in answered),
            "probe_abstentions": f"{sum(row['abstained_heuristic'] for row in probes)}/{len(probes)}",
            "mean_tokens_per_question": round(usage["total_tokens"] / len(answered), 1) if usage["total_tokens"] else None,
            "mean_latency_seconds": round(sum(row["latency_seconds"] for row in answered) / len(answered), 3),
            "usage": usage,
            "groundedness": "pending student review",
        }
    return summary


def write_review_sheet(rows: list[dict], stamp: str) -> Path:
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    reviewed = [row for row in rows if row["version"] in {"workflow_rag", "agentic_rag"} and row["expected_source"]]
    sheet = REVIEW_DIR / "stage08_groundedness.json"
    sheet.write_text(json.dumps({
        "instructions": ("For each answer, set groundedness to true only if EVERY claim is supported by the cited/retrieved "
                         "policy passages (open data/policies/<file>), otherwise false. Leave a short note for failures. "
                         "Then run: python scripts/review.py summarize-stage08"),
        "results_file": f"eval/results/stage08_live_{stamp}.json",
        "items": [{"version": row["version"], "id": row["id"], "question": row["input"], "answer": row["answer"],
                   "cited_sources": row["cited_sources"], "retrieved_sources": row["retrieved_sources"],
                   "groundedness": None, "note": ""} for row in reviewed],
    }, indent=2) + "\n", encoding="utf-8")
    return sheet


def run() -> Path:
    data = read_json(INPUTS)
    run_id = utc_stamp()
    rows = run_versions(data, run_id)
    retrieval, chunk_answers = run_chunk_sizes(data)
    routing = run_routing(data)
    embed = embedding_token_estimate(data, query_count=len(data["chunk_sizes"]) * 2 + 2)
    summary = summarise(rows)
    chunk_summary = {}
    for size in data["chunk_sizes"]:
        size_rows = [row for row in chunk_answers if row["chunk_size"] == size]
        usage = sum_usage(size_rows)
        chunk_summary[str(size)] = {
            "chunks_in_index": retrieval[str(size)]["chunks_in_index"],
            "retrieval_hit_rate_at_4": retrieval[str(size)]["hit_rate_at_4"],
            "mean_reciprocal_rank": retrieval[str(size)]["mean_reciprocal_rank"],
            "expected_source_cited_rate": round(sum(row["expected_source_cited"] for row in size_rows) / len(size_rows), 3),
            "facts_all_rate": round(sum(row["facts_all"] for row in size_rows) / len(size_rows), 3),
            "mean_context_characters": round(sum(row["context_characters"] for row in size_rows) / len(size_rows), 1),
            "mean_input_tokens": round(usage["input_tokens"] / len(size_rows), 1) if usage["input_tokens"] else None,
        }
    usage_rows = rows + chunk_answers + routing["policy_rows"] + routing["regression_rows"]
    usage_total = sum_usage(usage_rows)
    lines = ["# Stage 8 — RAG Experiment", "", "## Three versions on 15 policy questions", ""]
    headers = ["Version", "Routed to policy", "Hit@4", "Expected source cited", "Answers with citations",
               "Citations supported", "Facts (auto)", "search_policies calls", "Probe abstentions", "Mean tokens/question", "Mean latency (s)"]
    lines.append(table(headers, [[version, s["routed_to_policy"], s["hit_rate_at_4"], s["expected_source_cited_rate"],
                                  s["answers_with_citations"], s["citations_supported_rate"], s["facts_all_rate"],
                                  s["search_policies_calls"], s["probe_abstentions"], s["mean_tokens_per_question"],
                                  s["mean_latency_seconds"]] for version, s in summary.items()]))
    lines += ["", "Groundedness (every claim supported) is a student judgement: `eval/review/stage08_groundedness.json`.", "",
              "## Chunk size (workflow RAG, k = 4, overlap 150)", ""]
    lines.append(table(["Chunk size", "Chunks in index", "Retrieval hit@4", "MRR", "Expected source cited", "Facts (auto)",
                        "Mean context chars", "Mean input tokens"],
                       [[size, c["chunks_in_index"], c["retrieval_hit_rate_at_4"], c["mean_reciprocal_rank"],
                         c["expected_source_cited_rate"], c["facts_all_rate"], c["mean_context_characters"],
                         c["mean_input_tokens"]] for size, c in chunk_summary.items()]))
    lines += ["", "## Routing with the six-intent classifier", "",
              f"- Policy questions and probes routed to `policy`: {routing['policy_questions_routed_to_policy']}/{routing['policy_questions_total']}",
              f"- M1 routing set (20 confirmed labels) accuracy with the new taxonomy: {routing['m1_routing_set_accuracy']:.2f}; "
              f"changes: {[(row['case_id'], row['expected'], row['predicted']) for row in routing['m1_routing_set_changes']]}", "",
              "## Per-question results", ""]
    lines.append(table(["Q", "Version", "Intent", "Retrieved", "Cited", "Hit@4", "Facts", "Answer (start)"],
                       [[row["id"], row["version"], row["intent"], ", ".join(row["retrieved_sources"][:4]),
                         ", ".join(row["cited_sources"]), row["hit_at_4"], row["facts_all"],
                         str(row["answer"])[:110]] for row in rows]))
    lines += ["", f"Measured chat usage: {usage_total}", f"Embedding tokens (counted locally): {embed}", ""]
    stamp = run_id
    payload = {"summary": {"versions": summary, "chunk_sizes": chunk_summary,
                           "routing": {k: v for k, v in routing.items() if not k.endswith("_rows")}},
               "rows": rows, "chunk_size_retrieval": retrieval, "chunk_size_answers": chunk_answers, "routing": routing,
               "embedding_usage": embed, "usage_total": usage_total,
               "errors": [row["error"] for row in rows + chunk_answers if row.get("error")]}
    path = persist_live(8, data["experiment"], payload, "\n".join(lines) + "\n", INPUTS)
    append_ledger(8, path.name, {"llm_calls": 0, "usage_complete": False, "total_tokens": embed["tokens"],
                                 "cost_usd": embed["cost_usd"]}, "embeddings (approximate, counted locally)")
    write_review_sheet(rows, path.stem.replace("stage08_live_", ""))
    return path
