import os
from functools import lru_cache
from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

load_dotenv()


@lru_cache(maxsize=1)
def get_model():
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("Set OPENAI_API_KEY in .env to run live model requests.")
    return init_chat_model(
        os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
        model_provider="openai",
        temperature=0,
    )
