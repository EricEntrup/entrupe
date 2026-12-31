from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from entrupe import agent
from entrupe.skills.tailor_resume import generate as resume


def test_resume_filters_evidence(tmp_path, monkeypatch):
    path = tmp_path / "resume.md"
    path.write_text(
        "# Eric Entrup\n### Engineer — Example (2020–Present)\nBuilt search systems.\n"
        "### Skills\nPython; SQL\n### Education\n- B.S. Physics"
    )
    monkeypatch.setenv("RESUME_PATH", str(path))
    model = Mock()
    monkeypatch.setattr(agent, "openrouter_model", lambda name: model)
    writer = model.with_structured_output.return_value
    writer.invoke.return_value = resume.Draft(
        target="Search engineer",
        profile="Engineer focused on search.",
        skills=["Python", "Unverified"],
        highlights=[
            resume.Highlight(role=1, text="Built search systems.", evidence="Built search systems."),
            resume.Highlight(role=1, text="Unsupported", evidence="A fabricated citation."),
        ],
    )
    result = resume.tailor("Search engineer")
    assert result["skills"] == ["Python"]
    assert result["experience"][0]["bullets"] == ["Built search systems."]
    writer.invoke.return_value = None
    with pytest.raises(HTTPException) as error:
        resume.tailor("hello")
    assert error.value.status_code == 422


def test_resume_followup(monkeypatch):
    from langchain_core.messages import HumanMessage
    from langgraph.checkpoint.memory import InMemorySaver

    model = Mock()
    model.with_structured_output.return_value.invoke.return_value = agent.ScopeDecision(
        decision="resume"
    )
    saver = Mock(spec=InMemorySaver)
    saver.get.return_value = {"channel_values": {"messages": [HumanMessage("Search engineer")]}}
    monkeypatch.setattr(agent, "create_deep_agent", Mock())
    writer = Mock(return_value={"target": "Search engineer"})
    monkeypatch.setattr(agent, "tailor", writer)
    portfolio = agent.PortfolioAgent(model, [], "test", saver)
    result = portfolio.ask("Tailor my résumé to that role", "visitor")
    assert result["resume"]["target"] == "Search engineer"
    writer.assert_called_once_with("Search engineer\n\nTailor my résumé to that role")
