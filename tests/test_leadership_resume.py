from unittest.mock import Mock

import pytest

from entrupe import agent
from entrupe.skills.tailor_resume import generate as resume


@pytest.mark.parametrize("target,leadership", [
    ("Director of AI", True), ("Head of ML", True), ("VP Engineering", True),
    ("Engineering Manager", True), ("Principal AI Engineer", False),
    ("Engineer reporting to Director of AI", False), ("Assistant to the Director", False),
])
def test_target_title(target, leadership):
    assert resume.leadership_role(target) is leadership


@pytest.mark.parametrize("target", ["Director of AI", "AI Engineer"])
def test_rank_verified_evidence(monkeypatch, target):
    model = Mock()
    monkeypatch.setattr(agent, "openrouter_model", lambda name: model)
    build = "Implemented Python services for document indexing."
    lead = "Guided technical strategy and mentored engineers."
    launch = "Led programs from concept to deployment."
    source = f"### Engineer — Example (2020–Present)\n{build}\n{lead}\n{launch}"
    model.with_structured_output.return_value.invoke.return_value = resume.Draft(
        target=target, profile="Unverified", skills=[],
        highlights=[resume.Highlight(role=1, source_line=1, text="Invented outcome")],
    )
    result = resume.tailor(target + "\nPython indexing services", {"name": "Test", "bio": source})
    assert result["profile"] == (lead if target == "Director of AI" else build)
    bullets = result["experience"][0]["bullets"]
    assert set(bullets + [result["profile"]]) == {build, lead, launch}
    if target == "Director of AI":
        assert bullets[0] == launch
