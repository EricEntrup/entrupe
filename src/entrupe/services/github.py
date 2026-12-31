from urllib.parse import quote

from github import Auth, Github


class GitHubService:

    def __init__(
        self,
        token: str,
        exclude: tuple[str, ...] = (),
    ):
        client = Github(auth=Auth.Token(token=token), timeout=5, retry=0)
        self.client = client
        self.excluded = frozenset(exclude)
        self.repositories = {
            repo.full_name
            for repo in self.client.get_user().get_repos()
            if not repo.private and repo.full_name not in self.excluded
        }

    def _get_repository(self, name: str):
        if name not in self.repositories:
            raise ValueError("Repository unavailable")

        repo = self.client.get_repo(name)

        if repo.private or repo.full_name != name:
            raise ValueError("Repository unavailable")

        return repo

    def list_repositories(self) -> list[str]:
        return sorted(self.repositories)

    def list_files(
        self,
        repository: str,
        path: str = "",
    ) -> list[dict]:

        repo = self._get_repository(repository)
        contents = repo.get_contents(path)

        if not isinstance(contents, list):
            raise ValueError("Expected a directory")

        return [
            {
                "path": item.path,
                "type": item.type,
                "size": item.size,
            }
            for item in contents
        ]

    def read(
        self,
        repository: str,
        path: str,
        offset: int = 0,
        limit: int = 200,
    ) -> str:

        repo = self._get_repository(repository)

        revision = repo.get_branch(repo.default_branch).commit.sha

        file = repo.get_contents(path, ref=revision)

        if isinstance(file, list):
            raise ValueError("Expected a file")

        if file.size > 500_000 or file.encoding != "base64":
            raise ValueError("Unsupported file")

        lines = file.decoded_content.decode("utf-8-sig").splitlines()

        offset = max(0, offset)
        limit = min(max(1, limit), 500)

        selected = lines[offset : offset + limit]

        if not selected:
            return f"Total lines: {len(lines)}\n\nNo lines available."

        content = "\n".join(
            f"{number}: {line}"
            for number, line in enumerate(
                selected,
                start=offset + 1,
            )
        )

        url = (
            f"{repo.html_url}/blob/{revision}/{quote(path)}"
            f"#L{offset + 1}-L{offset + len(selected)}"
        )

        return f"Source: {url}\n" f"Total lines: {len(lines)}\n\n" f"{content}"

    def search(
        self,
        repository: str,
        query: str,
        limit: int = 10,
    ) -> list[dict]:

        self._get_repository(repository)

        if not query.strip() or ":" in query or len(query) > 100:
            raise ValueError("Provide a simple search term")

        results = self.client.search_code(f"{query} repo:{repository}")

        records = []

        for result in results:
            if result.repository.full_name != repository:
                continue

            records.append(
                {
                    "path": result.path,
                    "url": result.html_url,
                }
            )

            if len(records) >= min(max(1, limit), 20):
                break

        return records

    def commits(
        self,
        repository: str,
        path: str = "",
        limit: int = 10,
    ) -> list[dict]:

        repo = self._get_repository(repository)

        commits = repo.get_commits(path=path) if path else repo.get_commits()

        records = []

        for commit in commits:
            records.append(
                {
                    "sha": commit.sha,
                    "author": (commit.author.login if commit.author else None),
                    "message": commit.commit.message[:500],
                    "url": commit.html_url,
                }
            )

            if len(records) >= min(max(1, limit), 20):
                break

        return records
