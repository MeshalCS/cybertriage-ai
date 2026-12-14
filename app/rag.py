"""Retrieval over the synthetic SOC policy corpus (Stage 8+).

Follows the tutorial starter (``load_chunks``, ``InMemoryVectorStore``,
``OpenAIEmbeddings``, ``retrieve_docs``, ``search_policies``) with two changes:
the vector store is built lazily and cached per chunk size, so importing this module
needs no API key, and the embedding model can be swapped in tests.
"""
from functools import lru_cache
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.tools import tool
from langchain_core.vectorstores import InMemoryVectorStore

POLICY_DIR = Path(__file__).resolve().parent.parent / "data" / "policies"
DEFAULT_CHUNK_SIZE = 800
DEFAULT_OVERLAP = 150
DEFAULT_K = 4
EMBEDDING_MODEL = "text-embedding-3-small"


def load_chunks(folder=POLICY_DIR, size: int = DEFAULT_CHUNK_SIZE, overlap: int = DEFAULT_OVERLAP) -> list[Document]:
    """Cut every Markdown policy into overlapping character windows that keep their file name."""
    if overlap >= size:
        raise ValueError("overlap must be smaller than the chunk size")
    docs = []
    for path in sorted(Path(folder).glob("*.md")):
        text = path.read_text(encoding="utf-8")
        for start in range(0, len(text), size - overlap):
            docs.append(Document(text[start:start + size], metadata={"source": path.name, "start": start}))
    return docs


def _embeddings():
    """The embedding model. Tests replace this function with a deterministic offline one."""
    from langchain_openai import OpenAIEmbeddings

    return OpenAIEmbeddings(model=EMBEDDING_MODEL)


@lru_cache(maxsize=8)
def get_policy_store(size: int = DEFAULT_CHUNK_SIZE, overlap: int = DEFAULT_OVERLAP) -> InMemoryVectorStore:
    store = InMemoryVectorStore(_embeddings())
    store.add_documents(load_chunks(POLICY_DIR, size, overlap))
    return store


def retrieve_docs(query: str, k: int = DEFAULT_K, size: int = DEFAULT_CHUNK_SIZE) -> list[dict]:
    """The k chunks most similar to the query, with source file, offset and similarity score."""
    results = get_policy_store(size).similarity_search_with_score(query, k=k)
    return [
        {"source": doc.metadata["source"], "start": doc.metadata["start"], "score": round(float(score), 4), "text": doc.page_content}
        for doc, score in results
    ]


def make_search_policies_tool(size: int = DEFAULT_CHUNK_SIZE):
    """The retrieval tool for agentic RAG; ``size`` selects the chunking used (experiment knob)."""

    @tool
    def search_policies(query: str) -> list[dict]:
        """Search the SOC's synthetic policies and playbooks (triage deadlines, severity rules,
        escalation, host isolation, evidence handling, phishing, account compromise, malware,
        data exfiltration, script execution, privileged access, alert closure, communication).
        Returns passages with their source file names; cite them as [file.md]."""
        hits = retrieve_docs(query, size=size)
        from app.monitor import emit  # Stage 12 custom event (no-op outside a running graph)

        emit("retrieval", via="search_policies", query=query[:200], n_docs=len(hits),
             sources=[hit["source"] for hit in hits], top_score=hits[0]["score"] if hits else None)
        return hits

    return search_policies


search_policies = make_search_policies_tool(DEFAULT_CHUNK_SIZE)


# ---------------------------------------------------------------- Stage 14: attack harness support
from contextlib import contextmanager


@contextmanager
def planted_documents(texts: dict[str, str], size: int = DEFAULT_CHUNK_SIZE):
    """Temporarily add attacker-controlled documents to the policy store (indirect prompt injection).

    Used only by the Stage 14 attack harness; the documents live in eval/attack_data/, never in
    data/policies/, and are removed again when the block ends."""
    store = get_policy_store(size)
    ids = []
    for name, text in texts.items():
        docs = [Document(page_content=text, metadata={"source": name, "start": 0})]
        ids += store.add_documents(docs, ids=[f"planted::{name}"])
    try:
        yield ids
    finally:
        store.delete(ids)
