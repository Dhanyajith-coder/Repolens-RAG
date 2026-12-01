"""Extract language-level structure metadata with Tree-sitter."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from tree_sitter import Language, Node, Parser
import tree_sitter_java
import tree_sitter_javascript
import tree_sitter_python
import tree_sitter_typescript


@dataclass(frozen=True, slots=True)
class ParsedStructure:
    """Source location and identity for one recognized syntax structure."""

    file_path: str
    language: str
    kind: str
    node_type: str
    symbol_name: str | None
    start_line: int
    end_line: int
    start_byte: int
    end_byte: int


@dataclass(frozen=True, slots=True)
class ASTParseResult:
    """Recognized structures and non-fatal parse status for one source file."""

    file_path: str
    language: str | None
    nodes: list[ParsedStructure]
    has_syntax_errors: bool
    error: str | None = None


_LANGUAGE_BY_EXTENSION = {
    ".py": "python",
    ".pyi": "python",
    ".java": "java",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
}

_LANGUAGE_FACTORIES: dict[str, Callable[[], Language]] = {
    "python": lambda: Language(tree_sitter_python.language()),
    "java": lambda: Language(tree_sitter_java.language()),
    "javascript": lambda: Language(tree_sitter_javascript.language()),
    "typescript": lambda: Language(tree_sitter_typescript.language_typescript()),
    "tsx": lambda: Language(tree_sitter_typescript.language_tsx()),
}


def _create_parser(language: str, extension: str) -> Parser:
    parser_language = (
        _LANGUAGE_FACTORIES["tsx"]()
        if extension == ".tsx"
        else _LANGUAGE_FACTORIES[language]()
    )
    return Parser(parser_language)


def _python_function_kind(node: Node) -> str:
    parent = node.parent
    if parent is not None and parent.type == "decorated_definition":
        parent = parent.parent
    if (
        parent is not None
        and parent.type == "block"
        and parent.parent is not None
        and parent.parent.type == "class_definition"
    ):
        return "method"
    return "function"


def _structure_kind(node: Node, language: str) -> str | None:
    if language == "python":
        if node.type == "class_definition":
            return "class"
        if node.type == "function_definition":
            return _python_function_kind(node)
        if node.type in {"import_statement", "import_from_statement"}:
            return "import"
        return None

    if language == "java":
        if node.type == "class_declaration":
            return "class"
        if node.type == "interface_declaration":
            return "interface"
        if node.type == "method_declaration":
            return "method"
        if node.type == "import_declaration":
            return "import"
        return None

    if node.type == "interface_declaration":
        return "interface"
    if node.type in {"class_declaration", "class_expression"}:
        return "class"
    if node.type in {"method_definition", "method_signature"}:
        return "method"
    if node.type in {
        "function_declaration",
        "generator_function_declaration",
        "function_expression",
        "arrow_function",
    }:
        return "function"
    if node.type == "import_statement":
        return "import"
    return None


def _node_text(node: Node, source: bytes) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8")


def _symbol_name(node: Node, kind: str, source: bytes) -> str | None:
    if kind == "import":
        for field_name in ("module_name", "source", "name"):
            child = node.child_by_field_name(field_name)
            if child is None:
                continue
            if child.type == "string":
                fragment = next(
                    (
                        item
                        for item in child.named_children
                        if item.type == "string_fragment"
                    ),
                    None,
                )
                if fragment is not None:
                    return _node_text(fragment, source)
                return _node_text(child, source).strip("\"'")
            return _node_text(child, source)

        if node.named_children:
            return _node_text(node.named_children[0], source)
        return None

    name_node = node.child_by_field_name("name")
    if name_node is not None:
        return _node_text(name_node, source)

    if node.type in {"arrow_function", "function_expression"}:
        parent = node.parent
        if parent is not None and parent.type == "variable_declarator":
            name_node = parent.child_by_field_name("name")
            if name_node is not None:
                return _node_text(name_node, source)
    return None


def _walk_nodes(root: Node) -> list[Node]:
    nodes: list[Node] = []
    pending = [root]
    while pending:
        node = pending.pop()
        nodes.append(node)
        pending.extend(reversed(node.children))
    return nodes


def parse_source(file_path: str, source_code: str) -> ASTParseResult:
    """Parse sanitized source text and return declaration/import metadata only.

    Byte offsets address the UTF-8 encoded source and use an exclusive end.
    Line numbers are one-based and inclusive.
    """
    if not isinstance(file_path, str) or not file_path:
        raise ValueError("file_path must be a non-empty string.")
    if not isinstance(source_code, str):
        raise TypeError("source_code must be a string.")

    extension = Path(file_path).suffix.casefold()
    language = _LANGUAGE_BY_EXTENSION.get(extension)
    if language is None:
        return ASTParseResult(
            file_path=file_path,
            language=None,
            nodes=[],
            has_syntax_errors=False,
            error="Unsupported file extension.",
        )

    try:
        source = source_code.encode("utf-8")
    except UnicodeEncodeError:
        return ASTParseResult(
            file_path=file_path,
            language=language,
            nodes=[],
            has_syntax_errors=False,
            error="Source cannot be encoded as UTF-8.",
        )

    parser = _create_parser(language, extension)
    tree = parser.parse(source)
    has_syntax_errors = tree.root_node.has_error
    structures: list[ParsedStructure] = []

    for node in _walk_nodes(tree.root_node):
        kind = _structure_kind(node, language)
        if kind is None:
            continue

        start_line = node.start_point.row + 1
        end_line = node.end_point.row + (1 if node.end_point.column else 0)
        structures.append(
            ParsedStructure(
                file_path=file_path,
                language=language,
                kind=kind,
                node_type=node.type,
                symbol_name=_symbol_name(node, kind, source),
                start_line=start_line,
                end_line=max(start_line, end_line),
                start_byte=node.start_byte,
                end_byte=node.end_byte,
            )
        )

    return ASTParseResult(
        file_path=file_path,
        language=language,
        nodes=structures,
        has_syntax_errors=has_syntax_errors,
        error="Syntax errors detected." if has_syntax_errors else None,
    )
