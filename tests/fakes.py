"""Deterministic stand-ins for the chat model, shared by the Stage 6+ tests.

``FakeChat`` is a real LangChain ``BaseChatModel`` subclass, so callbacks (token and
trace collectors) fire exactly as they would for the OpenAI model. Each test scripts
the replies:

* ``respond(messages, tools) -> AIMessage`` for plain and tool-bound calls;
* ``structured(schema, messages) -> instance`` for ``with_structured_output`` calls.

Every call is logged in ``fake.calls`` so a test can check what the model was shown.
Replies carry a deterministic ``usage_metadata`` (about 4 characters per token). No
network call is made.
"""
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from pydantic import ConfigDict


def _default_respond(messages, tools):
    return AIMessage(content="ok")


def _default_structured(schema, messages):
    return None


class FakeChat(BaseChatModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    respond: Any = None
    structured: Any = None
    calls: list = []
    tools: Any = None
    fake_model_name: str = "fake-model"

    def __init__(self, respond=None, structured=None, **kwargs):
        super().__init__(
            respond=respond or _default_respond,
            structured=structured or _default_structured,
            calls=[],
            **kwargs,
        )

    @property
    def _llm_type(self) -> str:
        return "fake-chat"

    def _usage(self, messages, reply_text: str) -> dict:
        prompt_chars = sum(len(str(message.content)) for message in messages)
        input_tokens, output_tokens = prompt_chars // 4 + len(messages), len(reply_text) // 4 + 1
        return {"input_tokens": input_tokens, "output_tokens": output_tokens, "total_tokens": input_tokens + output_tokens}

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        messages = list(messages)
        schema = kwargs.get("structured_schema")
        if schema is not None:
            self.calls.append({"kind": "structured", "schema": schema.__name__, "messages": messages})
            parsed = self.structured(schema, messages)
            message = AIMessage(content="", additional_kwargs={"parsed": parsed})
        else:
            self.calls.append(
                {"kind": "chat", "messages": messages, "tools": [tool.name for tool in self.tools] if self.tools else None}
            )
            message = self.respond(messages, self.tools)
        update = {"response_metadata": {**message.response_metadata, "model_name": self.fake_model_name}}
        if message.usage_metadata is None:
            update["usage_metadata"] = self._usage(messages, str(message.content))
        return ChatResult(generations=[ChatGeneration(message=message.model_copy(update=update))])

    def bind_tools(self, tools, **kwargs):
        # model_copy is shallow, so the bound copy logs into the same ``calls`` list.
        return self.model_copy(update={"tools": tools})

    def with_structured_output(self, schema, **kwargs):
        return self.bind(structured_schema=schema) | RunnableLambda(lambda message: message.additional_kwargs["parsed"])

    def chat_calls(self):
        return [call for call in self.calls if call["kind"] == "chat"]

    def structured_calls(self):
        return [call for call in self.calls if call["kind"] == "structured"]


def install(monkeypatch, fake, modules=("app.nodes",)):
    """Make every listed module's get_model() return the fake."""
    for module in modules:
        monkeypatch.setattr(f"{module}.get_model", lambda: fake)
    return fake


def tool_call(name, args, call_id):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id, "type": "tool_call"}])


def human_texts(messages):
    return [message.content for message in messages if isinstance(message, HumanMessage)]


def last_human(messages):
    texts = human_texts(messages)
    return texts[-1] if texts else ""


def dangling_tool_calls(messages):
    """Tool call ids that have no ToolMessage answer in the history."""
    answered = {message.tool_call_id for message in messages if isinstance(message, ToolMessage)}
    return [
        call["id"]
        for message in messages
        if isinstance(message, AIMessage)
        for call in message.tool_calls
        if call["id"] not in answered
    ]


class KeywordEmbeddings:
    """Deterministic offline embeddings for retrieval tests: hashed bag of words, L2-normalised.

    Cosine similarity then measures word overlap, so a query that shares words with a policy
    retrieves it. This tests the RAG plumbing, not semantic quality (the live experiment uses
    OpenAI embeddings).
    """

    STOPWORDS = frozenset("a an and are as at be by can do does for from how i in is it its may must my of on or "
                          "our the this to was what when which who with within".split())

    def __init__(self, dimensions: int = 512):
        self.dimensions = dimensions

    def _vector(self, text: str) -> list[float]:
        import hashlib
        import math
        import re

        vector = [0.0] * self.dimensions
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            if word in self.STOPWORDS:
                continue
            bucket = int(hashlib.md5(word.encode()).hexdigest(), 16) % self.dimensions
            vector[bucket] += 1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]

    def embed_documents(self, texts):
        return [self._vector(text) for text in texts]

    def embed_query(self, text):
        return self._vector(text)

