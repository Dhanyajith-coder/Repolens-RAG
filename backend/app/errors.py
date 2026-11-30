"""Application errors mapped to HTTP responses."""


class RepoLensError(Exception):
    """Base error for expected RepoLens failures."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class RepositoryNotFoundError(RepoLensError):
    """Raised when a repository id is not present in the active dataset."""

    def __init__(self, repo_id: str) -> None:
        super().__init__(
            f"Repository '{repo_id}' was not found. Select a repository from the indexed dataset.",
            status_code=404,
        )
        self.repo_id = repo_id


class SymbolNotFoundError(RepoLensError):
    """Raised when a symbol id is missing from the repository graph."""

    def __init__(self, symbol_id: str, repo_id: str) -> None:
        super().__init__(
            f"Symbol '{symbol_id}' was not found in repository '{repo_id}'.",
            status_code=404,
        )
        self.symbol_id = symbol_id
        self.repo_id = repo_id


class FileNotFoundInRepoError(RepoLensError):
    """Raised when a requested path has no indexed chunks."""

    def __init__(self, file_path: str, repo_id: str) -> None:
        super().__init__(
            f"File '{file_path}' was not found in repository '{repo_id}'.",
            status_code=404,
        )
        self.file_path = file_path
        self.repo_id = repo_id


class LLMUnavailableError(RepoLensError):
    """Raised when Ollama is unreachable or the configured model is missing."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=503)
