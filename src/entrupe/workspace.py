# portfolio/workspace.py

from pathlib import Path


class Workspace:

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

        self.sources = self.root / "sources"
        self.knowledge = self.root / "knowledge"
        self.proposals = self.root / "proposals"

        self.instructions = self.root / "AGENTS.md"

        self.resume = self.sources / "resume.md"
        self.linkedin = self.sources / "linkedin.md"

        for directory in (
            self.sources,
            self.knowledge,
            self.proposals,
        ):
            directory.mkdir(parents=True, exist_ok=True)
