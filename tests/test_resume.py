from unittest.mock import Mock

from fastapi.testclient import TestClient

from entrupe import resume
from entrupe.api import app


def test_resume_filters_evidence(tmp_path, monkeypatch):
    path = tmp_path / "resume.md"
    path.write_text(
        "# Eric Entrup\n### Engineer — Example (2020–Present)\nBuilt search systems.\n"
        "### Skills\nPython; SQL\n### Education\n- B.S. Physics"
    )
    monkeypatch.setenv("RESUME_PATH", str(path))
    model = Mock()
    monkeypatch.setattr(resume, "openrouter_model", lambda name: model)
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
    with TestClient(app) as client:
        result = client.post("/api/resume", json={"message": "Search engineer"}).json()
        assert result["skills"] == ["Python"]
        assert result["experience"][0]["bullets"] == ["Built search systems."]
        assert result["degrees"] == ["B.S. Physics"]
        writer.invoke.return_value = None
        assert client.post("/api/resume", json={"message": "hello"}).status_code == 422
