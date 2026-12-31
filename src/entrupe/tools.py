from pathlib import Path

from langchain_core.tools import StructuredTool

from .services.document import DocumentService
from .services.github import GitHubService
from .services.knowledge import KnowledgeService


class GitHubTools:
    def __init__(self, token: str):
        self.github = GitHubService(token)

    def list_repositories(self) -> list[str]:
        """List the configured GitHub repositories."""
        return self.github.list_repositories()

    def list_files(self, repository: str, path: str = "") -> list[dict]:
        """List files in a specified GitHub repository and path."""
        return self.github.list_files(repository, path)

    def read_file(self, repository: str, path: str, offset: int = 0, limit: int = 200) -> str:
        """Read a file from a specified GitHub repository with optional offset and limit."""
        return self.github.read(repository, path, offset, limit)

    def search_code(self, repository: str, query: str, limit: int = 10) -> list[dict]:
        """Search for code in a specified GitHub repository."""
        return self.github.search(repository, query, limit)

    def list_commits(self, repository: str, path: str = "", limit: int = 10) -> list[dict]:
        """List commits for a specified GitHub repository and path."""
        return self.github.commits(repository, path, limit)

    def as_tools(self):
        return [
            StructuredTool.from_function(
                name="list_repositories",
                description="List the configured GitHub repositories.",
                func=self.list_repositories,
            ),
            StructuredTool.from_function(
                name="list_github_files",
                description="List files in a specified GitHub repository and path.",
                func=self.list_files,
            ),
            StructuredTool.from_function(
                name="read_github_file",
                description="Read lines from a GitHub repository file.",
                func=self.read_file,
            ),
            StructuredTool.from_function(
                name="search_code",
                description="Search for code in a specified GitHub repository.",
                func=self.search_code,
            ),
            StructuredTool.from_function(
                name="list_commits",
                description="List commits for a specified GitHub repository and path.",
                func=self.list_commits,
            ),
        ]


class KnowledgeTools:
    def __init__(self, knowledge_path: str | Path, proposals: Path):
        self.knowledge = KnowledgeService(knowledge_path, proposals)

    def list_files(self) -> list[str]:
        """List knowledge files in the workspace."""
        return self.knowledge.list_files()

    def read_file(self, path: str, offset: int = 0, limit: int = 200) -> str:
        """Read a knowledge file with optional offset and limit."""
        return self.knowledge.read(path, offset, limit)

    def as_tools(self):
        return [
            StructuredTool.from_function(
                name="list_knowledge_files",
                description="List knowledge files in the workspace.",
                func=self.list_files,
            ),
            StructuredTool.from_function(
                name="read_knowledge_file",
                description="Read a knowledge file with optional offset and limit.",
                func=self.read_file,
            ),
        ]


class DocumentTools:
    def __init__(self, path: str, source: str):
        self.document = DocumentService(Path(path))
        self.source = source

    def read(self, offset: int = 0, limit: int = 200) -> str:
        return self.document.read(offset, limit)

    def as_tools(self):
        return [
            StructuredTool.from_function(
                name=f"read_{self.source}",
                description=f"Read lines from Eric's {self.source} document.",
                func=self.read,
            )
        ]
