import json
import os
import re
from pathlib import Path

from fastapi import HTTPException
from langchain_core.exceptions import OutputParserException
from pydantic import BaseModel, Field, ValidationError, field_validator

from ...sources import document_paths


def shorten(value: str, limit: int) -> str:
    if not isinstance(value, str) or len(value) <= limit:
        return value
    prefix = value[:limit]
    sentence = prefix.rfind(". ")
    if sentence >= limit // 2:
        return prefix[:sentence + 1]
    return prefix.rsplit(" ", 1)[0].rstrip(",;:")


class Highlight(BaseModel):
    role: int
    text: str = Field(min_length=1, max_length=240)
    source_line: int = Field(ge=1)


    @field_validator("text", mode="before")
    @classmethod
    def fit_highlight(cls, value):
        return shorten(value, 240)


class Draft(BaseModel):
    target: str = Field(min_length=2, max_length=80)
    profile: str = Field(min_length=1, max_length=380)
    highlights: list[Highlight] = Field(min_length=1, max_length=11)
    skills: list[str] = Field(max_length=12)


    @field_validator("target", "profile", mode="before")
    @classmethod
    def fit_summary(cls, value, info):
        if info.field_name == "target" and isinstance(value, str):
            value = re.sub(r"^(?:job title|position|role):\s*", "", value.strip(), flags=re.I)
            # Keep abbreviations such as Sr. and product names such as .NET.
            value = re.split(r"\n|(?<!\bSr)(?<!\bJr)(?<!\bDr)(?<!\bSt)\.\s+(?=[A-Z])",
                             value, maxsplit=1).pop(0).strip()
        return shorten(value, 80 if info.field_name == "target" else 380)


SKILL = (Path(__file__).with_name("SKILL.md")).read_text(encoding="utf-8")
ROUTING, PROMPT = SKILL.split("## Writing")


def accomplishments(body: str, posting: str) -> list[str]:
    """Rank complete statements within a role, keeping ties in source order."""
    terms = set(re.findall(r"\w{4,}", posting.lower()))
    statements = []
    for line in body.splitlines():
        text = line.strip().removeprefix("- ").strip()
        if text.startswith("#"):
            continue
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text):
            if len(sentence) >= 20 and sentence not in statements:
                statements.append(sentence)
    return sorted(statements, key=lambda s: -len(terms.intersection(re.findall(r"\w+", s.lower()))))


def normalize_roles(source: str) -> str:
    """Recognize pasted job headings without requiring Markdown."""
    source = source.replace("\r\n", "\n")
    return re.sub(
        r"(?m)^(?!#|[-*•] )([^\n]{2,95}?)[ \t]+[—–|-][ \t]+([^\n]{1,90}?)[ \t]+"
        r"\(([^()\n]*\b(?:19|20)\d{2}[^()\n]*)\)[ \t]*$",
        r"### \1 — \2 (\3)", source,
    )


def evidence_profile(experience):
    """Promote source statements, never job requirements, into the summary."""
    statements = []
    for job in experience:
        bullets = job["bullets"]
        if len(bullets) > 1 and len(bullets[0]) <= 200:
            statement = bullets.pop(0)
            statements.append(statement if statement.endswith((".", "!", "?")) else statement + ".")
        if len(statements) == 2:
            break
    return " ".join(statements) or experience[0]["bullets"][0]


def tailor(posting: str, candidate: dict | None = None):
    from ...agent import openrouter_model

    if candidate:
        source = normalize_roles(candidate["bio"])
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
        if " — " in title and title.endswith(")") and accomplishments(body, posting):
            jobs[len(jobs) + 1] = (title, body)
        elif title.startswith("Education"):
            degrees = [
                line.removeprefix("- ") for line in body.splitlines()
                if line.startswith("- ") and not re.search(
                    r"clearance|TS/SCI|polygraph|top secret", line, re.IGNORECASE
                )
            ]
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
    lines = {number: accomplishments(body, posting) for number, (_, body) in history.items()}
    prompt += (" Keep the source vocabulary and exact metrics. Shorten or reorder clauses only. "
               "Do not combine unrelated projects or add outcomes. Prioritize the target role. Return only the job title in target, without any responsibilities or posting text.")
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
        try:
            draft = writer.invoke(messages)
        except (ValidationError, OutputParserException) as exc:
            if attempt:
                raise HTTPException(422, "Could not format the résumé. Try a shorter posting.") from exc
            messages.append(("system", "Return a concise valid draft with 6 highlights and 8 skills."))
            continue
        if not draft:
            raise HTTPException(422, "Paste a job description with responsibilities and requirements.")
        for item in draft.highlights:
            if item.role not in history:
                continue
            key = (item.role, item.source_line)
            if key in used or item.source_line > len(lines[item.role]):
                continue
            source_line = lines[item.role][item.source_line - 1]
            if len(source_line) >= 12 and source_line not in verified[item.role]:
                verified[item.role].append(source_line)
                used.add(key)
        missing = [number for number, bullets in verified.items() if not bullets]
        if not missing:
            break
        messages.append(("system", f"Include roles {missing}. Aim for 9 distinct source lines across all roles."))

    experience = []
    for number, (title, body) in history.items():
        bullets = verified[number]
        for i, statement in enumerate(lines[number], 1):
            if (number, i) not in used and statement not in bullets:
                bullets.append(statement)
        if bullets:
            experience.append({"title": title, "bullets": bullets[:10]})
    if not experience:
        raise HTTPException(422, "No experience could be verified for this role. Try a fuller posting.")
    return {
        "name": candidate["name"] if candidate else source.splitlines()[0].lstrip("# "),
        "target": draft.target,
        "profile": evidence_profile(experience),
        "experience": experience,
        "skills": [skill for skill in draft.skills if skill in skills or (not skills and skill in source)],
        "degrees": degrees,
    }
