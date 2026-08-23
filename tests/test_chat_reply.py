"""End-to-end chat_reply tests with a fake LLM client — guards against
missing awaits / broken provider fallback wiring reaching production."""
from types import SimpleNamespace

from core.ai import chat


class FakeCompletions:
    def __init__(self, content):
        self._content = content

    async def create(self, **kwargs):
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self._content, tool_calls=None))]
        )


class FakeClient:
    def __init__(self, content="hello!"):
        self.chat = SimpleNamespace(completions=FakeCompletions(content))


def _wire(monkeypatch, content="hello!"):
    provider = {"name": "openrouter", "api_key": "k", "base_url": "https://x"}
    async def fake_chain():
        return [(provider, "test/model")]
    monkeypatch.setattr(chat, "provider_model_chain", fake_chain)
    monkeypatch.setattr(chat, "get_client", lambda p: FakeClient(content))
    monkeypatch.setattr(chat, "prompt_block", lambda uid: "")
    monkeypatch.setattr(chat.db, "get_recent_chat", lambda uid, limit: [])
    saved = []
    monkeypatch.setattr(
        chat.db, "add_chat_message", lambda uid, role, text: saved.append((role, text))
    )
    return saved


def test_chat_reply_happy_path(monkeypatch):
    saved = _wire(monkeypatch, "hello!")
    reply = chat.chat_reply({"id": 1}, "hi")
    import asyncio
    assert asyncio.run(reply) == "hello!"
    assert ("user", "hi") in saved and ("assistant", "hello!") in saved


def test_chat_reply_falls_back_to_next_provider(monkeypatch):
    import asyncio

    good = {"name": "groq", "api_key": "k", "base_url": "https://g"}
    bad = {"name": "openrouter", "api_key": "k", "base_url": "https://x"}

    async def chain():
        return [(bad, "m1"), (good, "m2")]

    class FlakyClient(FakeClient):
        async def _boom(self, **kwargs):
            raise RuntimeError("provider down")

        def __init__(self):
            super().__init__("recovered!")
            self.chat.completions.create = self._boom

    monkeypatch.setattr(chat, "provider_model_chain", chain)
    clients = {"openrouter": FlakyClient(), "groq": FakeClient("recovered!")}
    monkeypatch.setattr(chat, "get_client", lambda p: clients[p["name"]])
    monkeypatch.setattr(chat, "prompt_block", lambda uid: "")
    monkeypatch.setattr(chat.db, "get_recent_chat", lambda uid, limit: [])
    monkeypatch.setattr(chat.db, "add_chat_message", lambda *a: None)

    assert asyncio.run(chat.chat_reply({"id": 1}, "hi")) == "recovered!"
