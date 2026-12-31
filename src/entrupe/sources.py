import logging
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()
DEFAULT_RESUME = Path(__file__).resolve().parents[2] / "data/default-resume.md"


def document_paths():
    documents = {}
    for name in ("resume", "linkedin"):
        path = os.getenv(f"{name.upper()}_PATH")
        if not path and name == "resume":
            path = DEFAULT_RESUME
        if path:
            try:
                if Path(path).read_text(encoding="utf-8").strip():
                    documents[name] = Path(path)
            except (OSError, UnicodeError):
                logging.warning("Unavailable document: %s", name)
    return documents


@lru_cache
def github_tools():
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if not token:
        return None
    try:
        from .tools import GitHubTools

        github = GitHubTools(token=token)
        if github.github.list_repositories():
            return github
    except Exception as exc:
        logging.warning("GitHub initialization failed: %s", type(exc).__name__)
    return None
