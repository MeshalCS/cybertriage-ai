import pytest

from tests.fakes import KeywordEmbeddings


@pytest.fixture
def offline_rag(monkeypatch):
    """Use deterministic offline embeddings for the policy store; never call the API."""
    import app.rag as rag

    rag.get_policy_store.cache_clear()
    monkeypatch.setattr(rag, "_embeddings", lambda: KeywordEmbeddings())
    yield rag
    rag.get_policy_store.cache_clear()


def pytest_configure(config):
    config.addinivalue_line("markers", "live: calls the real OpenAI API (skipped unless RUN_LIVE_TESTS=1)")


def pytest_collection_modifyitems(config, items):
    import os

    if os.getenv("RUN_LIVE_TESTS") == "1":
        return
    skip_live = pytest.mark.skip(reason="live API test; set RUN_LIVE_TESTS=1 to run")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip_live)
