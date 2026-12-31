import os
import re
from pathlib import Path

from fastapi import HTTPException
from pydantic import BaseModel, Field

from ...sources import document_paths


class Highlight(BaseModel):
    role: int
    text: str = Field(min_length=1, max_length=240)
    evidence: str = Field(min_length=12, max_length=1400)


class Draft(BaseModel):
    target: str = Field(min_length=2, max_length=80)
    profile: str = Field(min_length=1, max_length=380)
    highlights: list[Highlight] = Field(min_length=1, max_length=6)
    skills: list[str] = Field(max_length=12)


SKILL = (Path(__file__).with_name("SKILL.md")).read_text(encoding="utf-8")
ROUTING, PROMPT = SKILL.split("## Writing")


def tailor(posting: str, candidate: dict | None = None):
    from ...agent import openrouter_model

    if candidate:
        source = candidate["bio"]
    else:
        path = document_paths().get("resume")
        if not path:
            raise HTTPException(503, "The résumé is unavailable.")
        source = path.read_text(encoding="utf-8")
    sections = re.split(r"(?m)^### ", source)
    jobs = {}
    skills = set()
    degrees = []
    for section in sections[1:]:
        title, _, body = section.partition("\n")
        body = body.split("\n## ")[0].strip()
        if " — " in title and title.endswith(")"):
            jobs[len(jobs) + 1] = (title, body)
        elif title.startswith("Education"):
            degrees = [line.removeprefix("- ") for line in body.splitlines() if line.startswith("- ")]
        elif ";" in body:
            skills.update(item.strip() for item in body.split(";"))

    prompt = PROMPT
    if candidate and not jobs:
        jobs[1] = ("Selected accomplishments", source)
        prompt += "\nFor unstructured profiles, use role 1 for every highlight. Return no skills."
    if not jobs:
        raise HTTPException(503, "The résumé has no recognized experience entries.")

    model = openrouter_model(os.getenv("OPENAI_MODEL") or "openai/gpt-4o-mini")
    writer = model.with_structured_output(Draft, method="function_calling")
    draft = writer.invoke([("system", prompt), ("human", source), ("human", posting)])
    if not draft:
        raise HTTPException(422, "Paste a job description with responsibilities and requirements.")

    experience = []
    for number, (title, body) in jobs.items():
        bullets = [
            item.text for item in draft.highlights
            if item.role == number and len(item.evidence.strip()) >= 12
            and " ".join(item.evidence.split()) in " ".join(body.split())
        ]
        if bullets:
            experience.append({"title": title, "bullets": bullets})
    if not experience:
        raise HTTPException(422, "No experience could be verified for this role. Try a fuller posting.")
    return {
        "name": candidate["name"] if candidate else source.splitlines()[0].lstrip("# "),
        "target": draft.target,
        "profile": draft.profile,
        "experience": experience,
        "skills": [skill for skill in draft.skills if skill in skills],
        "degrees": degrees,
    }
