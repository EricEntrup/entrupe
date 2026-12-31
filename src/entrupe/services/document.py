from pathlib import Path


class DocumentService:

    def __init__(self, filepath: Path):
        self.filepath = filepath

    def read(self, offset: int = 0, limit: int = 200) -> str:
        if not self.filepath.is_file():
            return "Document unavailable."

        lines = self.filepath.read_text(encoding="utf-8").splitlines()

        offset = max(0, offset)
        limit = min(max(1, limit), 500)

        content = "\n".join(
            f"{number}: {line}"
            for number, line in enumerate(
                lines[offset : offset + limit],
                start=offset + 1,
            )
        )

        return f"Total lines: {len(lines)}\n\n{content}"
