"""Filter Git tree entries using path and size metadata only."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ingestion.git_tree_reader import GitTreeEntry

DEFAULT_MAX_FILE_SIZE_BYTES = 1024 * 1024

_EXCLUDED_DIRECTORIES = frozenset(
    {
        "node_modules",
        "vendor",
        ".venv",
        "venv",
        "__pycache__",
        ".git",
        "build",
        "dist",
        "target",
        "out",
        ".cache",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".tox",
        ".nox",
        ".next",
        ".nuxt",
        ".parcel-cache",
        ".turbo",
        "coverage",
        "htmlcov",
        ".nyc_output",
    }
)

_BINARY_EXTENSIONS = frozenset(
    {
        ".7z",
        ".a",
        ".aac",
        ".aiff",
        ".apk",
        ".avi",
        ".bin",
        ".bmp",
        ".bz2",
        ".class",
        ".com",
        ".dll",
        ".dmg",
        ".doc",
        ".docx",
        ".dylib",
        ".egg",
        ".eot",
        ".exe",
        ".flac",
        ".flv",
        ".gif",
        ".gz",
        ".heic",
        ".ico",
        ".jar",
        ".jpeg",
        ".jpg",
        ".lib",
        ".m4a",
        ".m4v",
        ".mkv",
        ".mov",
        ".mp3",
        ".mp4",
        ".msi",
        ".o",
        ".obj",
        ".otf",
        ".pdf",
        ".png",
        ".ppt",
        ".pptx",
        ".psd",
        ".pyc",
        ".pyd",
        ".rar",
        ".rpm",
        ".so",
        ".sqlite",
        ".tar",
        ".tgz",
        ".tif",
        ".tiff",
        ".ttf",
        ".war",
        ".wav",
        ".webm",
        ".webp",
        ".whl",
        ".wmv",
        ".woff",
        ".woff2",
        ".wma",
        ".xls",
        ".xlsx",
        ".xz",
        ".zip",
    }
)


@dataclass(frozen=True, slots=True)
class ExcludedFile:
    """A Git tree entry and the reason it was filtered out."""

    entry: GitTreeEntry
    reason: str


@dataclass(frozen=True, slots=True)
class FileFilterResult:
    """Included Git tree entries and excluded entries with reasons."""

    included: list[GitTreeEntry]
    excluded: list[ExcludedFile]
    max_file_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES


def _exclusion_reason(
    path: str,
    size: int,
    mode: int,
    max_file_size_bytes: int,
) -> str | None:
    if mode == 0o120000:
        return "symbolic link"

    normalized_path = path.replace("\\", "/").casefold()
    components = normalized_path.split("/")
    filename = components[-1]

    excluded_directory = next(
        (
            component
            for component in components[:-1]
            if component in _EXCLUDED_DIRECTORIES
        ),
        None,
    )
    if excluded_directory is not None:
        return f"inside excluded directory '{excluded_directory}'"

    if (
        filename.endswith(
            (".min.js", ".min.mjs", ".min.css", ".map", ".bundle.js")
        )
        or ".generated." in filename
        or ".gen." in filename
        or ".designer." in filename
        or filename.startswith(("generated_", "generated."))
        or filename.endswith(
            (
                ".g.cs",
                ".g.i.cs",
                ".g.ts",
                ".g.js",
                ".g.py",
                ".g.go",
                ".g.rs",
                ".g.vb",
                ".gen.cs",
                ".gen.ts",
                ".gen.go",
                "_pb2.py",
                "_pb2_grpc.py",
                "_pb.js",
                ".pb.go",
                ".pb.ts",
                "_pb.d.ts",
            )
        )
    ):
        return "generated file"

    dot_index = filename.rfind(".")
    extension = filename[dot_index:] if dot_index >= 0 else ""
    if extension in _BINARY_EXTENSIONS:
        return f"binary file extension '{extension}'"

    if size > max_file_size_bytes:
        return f"file size {size} bytes exceeds limit of {max_file_size_bytes} bytes"

    return None


def filter_files(
    entries: Sequence[GitTreeEntry],
    max_file_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES,
) -> FileFilterResult:
    """Filter Git tree entries without opening or reading their blob contents."""
    if (
        isinstance(max_file_size_bytes, bool)
        or not isinstance(max_file_size_bytes, int)
        or max_file_size_bytes < 0
    ):
        raise ValueError("max_file_size_bytes must be a non-negative integer.")

    included: list[GitTreeEntry] = []
    excluded: list[ExcludedFile] = []
    for entry in entries:
        reason = _exclusion_reason(
            entry.path,
            entry.size,
            entry.mode,
            max_file_size_bytes,
        )
        if reason is None:
            included.append(entry)
        else:
            excluded.append(ExcludedFile(entry=entry, reason=reason))

    return FileFilterResult(
        included=included,
        excluded=excluded,
        max_file_size_bytes=max_file_size_bytes,
    )
