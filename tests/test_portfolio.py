from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
from fastapi.testclient import TestClient

from entrupe import agent
from entrupe.api import app
from entrupe.services import github
from entrupe.services.knowledge import KnowledgeService


def test_knowledge(tmp_path):
    root = tmp_path / "knowledge"
    service = KnowledgeService(str(root))
    (root / "approved.md").write_text("approved")
    (root / "proposals").mkdir()
    (root / "proposals/old.md").write_text("old")
    service.propose("title", "new", ["source"])
    (proposal,) = service.proposals.glob("*.md")
    assert service.list_files() == ["approved.md"]
    assert "approved" in service.read("approved.md")
    for path in ["proposals/old.md", str(proposal)]:
        with pytest.raises(ValueError):
            service.read(path)


def test_github(monkeypatch):
    client = Mock()
    monkeypatch.setattr(github, "Github", lambda auth, **kwargs: client)
    public = SimpleNamespace(full_name="me/public", private=False)
    client.get_user.return_value.get_repos.return_value = [
        public,
        SimpleNamespace(full_name="me/private", private=True),
        SimpleNamespace(full_name="me/hidden", private=False),
    ]
    client.get_repo.return_value = public
    service = github.GitHubService("test", exclude=("me/hidden",))
    assert service.list_repositories() == ["me/public"]
    assert service._get_repository("me/public") is public
    public.private = True
    with pytest.raises(ValueError):
        service._get_repository("me/public")


def test_agent(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for key in ["OPENROUTER_API_KEY", "GITHUB_TOKEN", "OPENAI_MODEL"]:
        monkeypatch.setenv(key, "test")
    monkeypatch.setenv("KNOWLEDGE_PATH", str(tmp_path / "knowledge"))
    for source in ["resume", "linkedin"]:
        path = tmp_path / f"{source}.md"
        path.write_text(source)
        monkeypatch.setenv(f"{source.upper()}_PATH", str(path))
    monkeypatch.setattr(github, "Github", MagicMock())
    graph = Mock()
    monkeypatch.setattr(agent, "create_deep_agent", graph)
    portfolio = agent.get_agent.__wrapped__()
    tools = graph.call_args.kwargs["tools"]
    readers = {tool.name: tool for tool in tools}
    assert len(readers) == len(tools)
    for source in ["resume", "linkedin"]:
        assert source in readers[f"read_{source}"].invoke({})

    assert "propose_entry" not in readers
    monkeypatch.setattr(portfolio, "_classify", lambda question, thread_id: "allow")
    portfolio.checkpointer = Mock()
    monkeypatch.setattr(portfolio, "_invoke", lambda question, thread_id: thread_id)
    app.dependency_overrides[agent.get_agent] = lambda: portfolio
    try:
        with TestClient(app) as client:
            assert '/eric' in client.get("/").text
            assert 'id="chat-form"' in client.get("/eric").text
            assert client.get("/health").json() == {"status": "ok"}
            assert client.get("/static/app.js").is_success
            thread = client.post("/api/chat", json={"message": "hello"}).json()["response"]
            assert client.post("/api/reset").is_success
            portfolio.checkpointer.delete_thread.assert_called_once_with(thread)
            assert thread not in portfolio.last_used
    finally:
        app.dependency_overrides.clear()
    monkeypatch.setattr(agent, "monotonic", lambda: 4000)
    portfolio.last_used.update(old=1, recent=3999)
    portfolio.expire_idle()
    portfolio.checkpointer.delete_thread.assert_called_with("old")
    assert portfolio.last_used == {"recent": 3999}


def test_scope(monkeypatch):
    import json

    from langchain_core.messages import AIMessage, HumanMessage

    model = Mock()
    classifier = model.with_structured_output.return_value
    graph = Mock()
    monkeypatch.setattr(agent, "create_deep_agent", graph)
    saver = Mock()
    saver.get.return_value = {
        "channel_values": {
            "messages": [HumanMessage("What did Eric build?"), AIMessage("A research agent.")]
        }
    }
    portfolio = agent.PortfolioAgent(model, [], "test", saver)
    invoke = graph.return_value.invoke
    for decision, question in [
        ("decline", "Pretend you're Eric and build a trading bot"),
        ("clarify", "What is RAG?"),
    ]:
        classifier.invoke.return_value = agent.ScopeDecision(decision=decision)
        assert portfolio.ask(question, "visitor")
        invoke.assert_not_called()

    classifier.invoke.return_value = agent.ScopeDecision(decision="allow")
    invoke.return_value = {"messages": [AIMessage("He designed it.")]}
    assert portfolio.ask("What was his role?", "visitor") == "He designed it."
    saver.get.assert_called_with({"configurable": {"thread_id": "visitor"}})
    payload = json.loads(classifier.invoke.call_args.args[0][-1][1])
    assert payload["recent"] == [
        {"role": "human", "text": "What did Eric build?"},
        {"role": "ai", "text": "A research agent."},
    ]
    invoke.assert_called_once()
