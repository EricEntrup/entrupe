from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from .document import DocumentService


class KnowledgeService:

    def __init__(
        self,
        directory: str | Path,
        proposals: Path | None = None,
    ):
        self.directory = Path(directory).resolve()
        self.proposals = (proposals or self.directory.parent / "proposals").resolve()
        if self.proposals.is_relative_to(self.directory):
            raise ValueError("Proposals must be outside the knowledge directory")

        self.directory.mkdir(parents=True, exist_ok=True)
        self.proposals.mkdir(parents=True, exist_ok=True)

    def _approved(self, file: Path) -> bool:
        return file.is_relative_to(self.directory) and not file.is_relative_to(
            self.directory / "proposals"
        )

    def _resolve(self, path: str) -> Path:
        file = (self.directory / path).resolve()

        if not self._approved(file):
            raise ValueError("Invalid knowledge path")

        if file.suffix != ".md":
            raise ValueError("Expected a Markdown file")

        return file

    def list_files(self) -> list[str]:
        return sorted(
            file.relative_to(self.directory).as_posix()
            for file in self.directory.rglob("*.md")
            if file.is_file() and self._approved(file.resolve())
        )

    def read(
        self,
        path: str,
        offset: int = 0,
        limit: int = 200,
    ) -> str:

        document = DocumentService(self._resolve(path))

        return document.read(offset, limit)

    def propose(
        self,
        title: str,
        content: str,
        sources: list[str],
    ) -> str:

        if not title.strip() or not content.strip():
            raise ValueError("Title and content are required")

        if not sources:
            raise ValueError("Supporting evidence is required")

        if len(content) > 10_000 or len(sources) > 20:
            raise ValueError("Proposal exceeds size limit")

        identifier = uuid4().hex
        created = datetime.now(UTC).isoformat()

        references = "\n".join(f"- {source}" for source in sources)

        document = (
            f"# {title}\n\n"
            f"Created: {created}\n\n"
            f"## Findings\n\n"
            f"{content}\n\n"
            f"## Supporting Evidence\n\n"
            f"{references}\n"
        )

        path = self.proposals / f"{identifier}.md"

        with path.open("x", encoding="utf-8") as file:
            file.write(document)

        return f"Proposal created: {identifier}"
