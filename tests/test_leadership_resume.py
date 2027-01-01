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


@pytest.mark.parametrize("supported,cohesive", [(True, True), (False, True), (True, False)])
def test_narrative_review(monkeypatch, supported, cohesive):
    model = Mock()
    monkeypatch.setattr(agent, "openrouter_model", lambda name: model)
    profile = ("I guide engineers at Example through delivery. At Studio, I apply that "
               "experience to shaping product strategy for a new platform.")
    writer, reviewer = Mock(), Mock()
    model.with_structured_output.side_effect = [writer, reviewer]
    writer.invoke.return_value = resume.Draft(
        target="Director of AI", profile=profile, skills=[],
        highlights=[resume.Highlight(role=n, source_line=1, text="Ignored") for n in (1, 2)],
    )
    reviewer.invoke.return_value = resume.ProfileReview(supported=supported, cohesive=cohesive)
    source = ("### Lead — Example (2020–Present)\nGuided engineers through delivery.\n"
              "### Founder — Studio (2025–Present)\nLed product strategy for a new platform.")
    result = resume.tailor("Director of AI with hiring authority", {"name": "Test", "bio": source})
    assert (result["profile"] == profile) == (supported and cohesive)
    assert "hiring authority" not in str(reviewer.invoke.call_args)
    assert result["experience"][0]["bullets"] == ["Guided engineers through delivery."]


def test_unsupported_metric():
    model = Mock()
    text = "I led the research team through deployment and grew our sales by 50% in one year."
    assert resume.reviewed_profile(model, text, '{"positions": {}}') is None
    model.with_structured_output.assert_not_called()


def test_review_can_repair_a_disjointed_profile():
    model = Mock()
    correction = "I guide engineers at Example through delivery. At Studio I lead product strategy for a new platform."
    model.with_structured_output.return_value.invoke.return_value = resume.ProfileReview(
        supported=True, cohesive=True, correction=correction
    )
    material = '{"positions":{"1":{"title":"Example","lines":{"1":"Guided engineers through delivery."}},' \
               '"2":{"title":"Studio","lines":{"1":"Led product strategy for a new platform."}}}}'
    assert resume.reviewed_profile(model, "Example — Guided engineers through delivery and implementation. "
                                  "Studio — Led product strategy for a new platform.", material) == correction


def test_summary_overlap():
    profile = "I lead product strategy for a platform turning professional experience into an interactive AI portfolio."
    assert resume.repeats_profile("I lead product strategy for an interactive AI portfolio platform.", profile)
    assert not resume.repeats_profile("Scaled an interactive AI portfolio platform for 200 customers.", profile)


@pytest.mark.parametrize("writer_marks", [True, False])
def test_remove_paraphrases_and_backfill(monkeypatch, writer_marks):
    model = Mock()
    monkeypatch.setattr(agent, "openrouter_model", lambda name: model)
    writer, reviewer = Mock(), Mock()
    model.with_structured_output.side_effect = [writer, reviewer]
    profile = "I guide junior staff as they grow into technical leaders. I also work with clients to set priorities."
    ref = resume.Highlight(role=1, source_line=1)
    writer.invoke.return_value = resume.Draft(target="Director", profile=profile, skills=[], highlights=[ref],
                                               profile_sources=[ref] if writer_marks else [])
    reviewer.invoke.return_value = resume.ProfileReview(
        supported=True, cohesive=True, redundant=[] if writer_marks else [ref, resume.Highlight(role=2, source_line=99)])
    proof = "Designed a training program for 20 engineers."
    source = "### Lead — Example (2020–Present)\nMentored new engineers.\n" + proof
    result = resume.tailor("Director", {"name": "Test", "bio": source})
    assert result["experience"][0]["bullets"] == [proof]
    assert result["profile"] == profile


def test_reworded_platform_description():
    summary = "I lead product strategy and AI architecture at Example, where I developed a platform for interactive AI portfolios."
    line = "I lead product strategy, AI architecture, implementation and deployment for a platform that turns professional experience into an interactive AI portfolio."
    assert resume.repeats_profile(line, summary)
    assert not resume.repeats_profile("Integrated subscription management and one-time purchases.", summary)


def test_shared_phrase_across_sentences():
    summary = ("I advance AI research and product strategy while mentoring engineers. "
               "As founder, I focus on developing an interactive AI portfolio platform.")
    line = ("I lead product strategy, AI architecture, implementation and deployment for "
            "a platform that turns professional experience into an interactive AI portfolio.")
    assert resume.repeats_profile(line, summary)
    assert not resume.repeats_profile("Launched an interactive AI portfolio platform for 400 engineers.", summary)


def test_tenure_and_relevance():
    from datetime import date

    now = date(2027, 1, 1)
    recent = "Founder — A (December 2026–Present)"
    long = "Engineer — B (2020–Present)"
    assert resume.tenure_years(recent, now) == pytest.approx(1 / 12)
    assert resume.tenure_years(long, now) == 7
    assert resume.tenure_years("Analyst — C (2018–2020)", now) == 2
    assert resume.tenure_years("Engineer — D (undated)", now) == 1
    history = {1: (recent, ""), 2: (long, ""), 3: ("Analyst — C (2018–2020)", "")}
    lines = {1: ["Led product strategy for AI teams."] * 10,
             2: ["Led product strategy for AI teams."] * 6, 3: ["Studied data."]}
    assert resume.experience_budget(history, lines, "AI strategy", True, now) == {1: 3, 2: 5, 3: 1}
    lines[2] = ["Prepared monthly reports."] * 6
    assert resume.experience_budget(history, lines, "AI product strategy", True, now)[1] > 4


def test_signup_is_not_implementation():
    bare = "Integrated Stripe Checkout, subscription management and one-time purchases."
    proof = "Built per-account usage tracking for model costs."
    assert resume.accomplishments(bare + " " + proof, "Director of AI") == [proof]
    assert not resume.accomplishments("Signed up for a vendor account.", "Engineer")
    assert resume.accomplishments("Integrated checkout with idempotent webhooks.", "Engineer")


@pytest.mark.parametrize("count", [39, 40, 50, 51])
def test_summary_length(monkeypatch, count):
    model = Mock()
    monkeypatch.setattr(agent, "openrouter_model", lambda name: model)
    writer, reviewer = Mock(), Mock()
    model.with_structured_output.side_effect = [writer, reviewer, reviewer]
    writer.invoke.return_value = resume.Draft(
        target="Director", profile="word " * (count - 1) + "word.", skills=[],
        highlights=[resume.Highlight(role=1, source_line=1)])
    reviewer.invoke.side_effect = [
        resume.ProfileReview(supported=True, cohesive=True),
        resume.ProfileReview(supported=True, cohesive=True, correction="term " * 44 + "term.")]
    source = "### Lead — Example (2020–Present)\n" + "Technical strategy and delivery. " * 20
    result = resume.tailor("Director", {"name": "Test", "bio": source})
    assert len(result["profile"].split()) == (count if 40 <= count <= 50 else 45)


def test_fitted_profile_uses_intact_statements():
    product = "I lead product development for a platform that gives professionals a place to organize and share their experience."
    research = "Mentored research engineers and worked with customers to set the direction of multiple programs."
    jobs = [{"title": "Founder — Example (2026–Present)", "bullets": [product, "Built a prototype."]},
            {"title": "Lead — Other Company (2020–Present)", "bullets": [research, "Designed models."]}]
    text = resume.fitted_profile(jobs, {1: 3, 2: 5})
    assert 40 <= len(text.split()) <= 50
    assert product in text and research.lower() in text.lower()
    assert text.index("Other Company") < text.index("Example")
