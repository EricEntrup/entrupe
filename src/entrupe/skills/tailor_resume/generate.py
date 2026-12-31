import json
import os
import re
from pathlib import Path

from fastapi import HTTPException
from pydantic import BaseModel, Field

from ...sources import document_paths


class Highlight(BaseModel):
    role: int
    text: str = Field(min_length=1, max_length=240)
    source_line: int = Field(ge=1)


class Draft(BaseModel):
    target: str = Field(min_length=2, max_length=80)
    profile: str = Field(min_length=1, max_length=380)
    highlights: list[Highlight] = Field(min_length=1, max_length=11)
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
        prompt += "\nFor unstructured profiles, use role 1 for every highlight. Select only verbatim skills from the source."
    if not jobs:
        raise HTTPException(503, "The résumé has no recognized experience entries.")

    model = openrouter_model(os.getenv("OPENAI_MODEL") or "openai/gpt-4o-mini")
    writer = model.with_structured_output(Draft, method="function_calling")
    history = dict(list(jobs.items())[:3])
    lines = {number: [line.strip().removeprefix("- ") for line in body.splitlines()
                      if len(line.strip()) >= 12] for number, (_, body) in history.items()}
    positions = {n: {"title": history[n][0], "lines": dict(enumerate(values, 1))}
                 for n, values in lines.items()}
    material = json.dumps({"positions": positions, "skills": sorted(skills)}, ensure_ascii=False)
    prompt += ("\nFor evidence use the integer source_line within each role. "
               "Use different source lines for distinct bullets. Avoid generic phrases "
               "like results-driven and proven ability. Do not infer achievements from the posting.")
    used = set()
    messages = [("system", prompt), ("human", material), ("human", posting)]
    verified = {number: [] for number in history}
    for attempt in range(2):
        draft = writer.invoke(messages)
        if not draft:
            raise HTTPException(422, "Paste a job description with responsibilities and requirements.")
        for item in draft.highlights:
            if item.role not in history:
                continue
            key = (item.role, item.source_line)
            if key in used or item.source_line > len(lines[item.role]):
                continue
            source_line = lines[item.role][item.source_line - 1]
            if len(source_line) >= 12 and item.text not in verified[item.role]:
                verified[item.role].append(item.text)
                used.add(key)
        missing = [number for number, bullets in verified.items() if not bullets]
        if not missing and len(used) >= 8:
            break
        messages.append(("system", f"Include roles {missing}. Aim for 9 distinct source lines across all roles."))

    experience = []
    for number, (title, body) in history.items():
        bullets = verified[number]
        if not bullets:
            bullets = [line.strip()[2:] for line in body.splitlines()
                       if line.strip().startswith("- ") and len(line) > 20][:1]
        if bullets:
            experience.append({"title": title, "bullets": bullets[:10]})
    if not experience:
        raise HTTPException(422, "No experience could be verified for this role. Try a fuller posting.")
    return {
        "name": candidate["name"] if candidate else source.splitlines()[0].lstrip("# "),
        "target": draft.target,
        "profile": draft.profile,
        "experience": experience,
        "skills": [skill for skill in draft.skills if skill in skills or (not skills and skill in source)],
        "degrees": degrees,
    }
