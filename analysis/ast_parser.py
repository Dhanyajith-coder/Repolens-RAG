"""Extract language-level structure metadata with Tree-sitter."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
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
class ParsedRelationshipSyntax:
    """Metadata for one import, call, inheritance edge, or identifier use."""

    kind: str
    target_name: str
    start_byte: int
    end_byte: int
    start_line: int
    end_line: int
    target_start_byte: int
    target_end_byte: int
    alias: str | None = None
    imported_name: str | None = None
    receiver: str | None = None


@dataclass(frozen=True, slots=True)
class ASTParseResult:
    """Recognized structures and non-fatal parse status for one source file."""

    file_path: str
    language: str | None
    nodes: list[ParsedStructure]
    has_syntax_errors: bool
    error: str | None = None
    relationship_syntax: list[ParsedRelationshipSyntax] = field(default_factory=list)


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


def _expression_name(node: Node, source: bytes) -> str:
    if node.type in {"attribute", "member_expression"}:
        object_node = node.child_by_field_name("object")
        name_node = (
            node.child_by_field_name("attribute")
            or node.child_by_field_name("property")
        )
        if object_node is not None and name_node is not None:
            return (
                f"{_expression_name(object_node, source)}."
                f"{_node_text(name_node, source)}"
            )
    if node.type == "generic_type" and node.named_children:
        return _expression_name(node.named_children[0], source)
    return _node_text(node, source).strip("\"'")


def _line_bounds(node: Node) -> tuple[int, int]:
    start_line = node.start_point.row + 1
    end_line = node.end_point.row + (1 if node.end_point.column else 0)
    return start_line, max(start_line, end_line)


def _syntax_item(
    kind: str,
    target_name: str,
    node: Node,
    target_node: Node,
    source: bytes,
    alias: str | None = None,
    imported_name: str | None = None,
    receiver: str | None = None,
) -> ParsedRelationshipSyntax:
    start_line, end_line = _line_bounds(node)
    return ParsedRelationshipSyntax(
        kind=kind,
        target_name=target_name,
        start_byte=node.start_byte,
        end_byte=node.end_byte,
        start_line=start_line,
        end_line=end_line,
        target_start_byte=target_node.start_byte,
        target_end_byte=target_node.end_byte,
        alias=alias,
        imported_name=imported_name,
        receiver=receiver,
    )


def _string_value(node: Node, source: bytes) -> str:
    fragment = next(
        (child for child in node.named_children if child.type == "string_fragment"),
        None,
    )
    if fragment is not None:
        return _node_text(fragment, source)
    return _node_text(node, source).strip("\"'")


def _python_import_syntax(
    node: Node,
    source: bytes,
) -> list[ParsedRelationshipSyntax]:
    is_from_import = node.type == "import_from_statement"
    module_node = node.child_by_field_name("module_name") if is_from_import else None
    import_nodes = [
        child
        for child in node.named_children
        if module_node is None or child.id != module_node.id
    ]
    results: list[ParsedRelationshipSyntax] = []
    for imported in import_nodes:
        name_node = imported.child_by_field_name("name")
        alias_node = imported.child_by_field_name("alias")
        if name_node is not None:
            imported_name = _expression_name(name_node, source)
            alias = _node_text(alias_node, source) if alias_node is not None else None
        else:
            imported_name = _expression_name(imported, source)
            alias = None

        if is_from_import and module_node is not None:
            target_node = module_node
            target_name = _expression_name(module_node, source)
            target_alias = alias
            bound_name = imported_name
        else:
            target_node = name_node if name_node is not None else imported
            target_name = _expression_name(target_node, source)
            target_alias = alias
            bound_name = None

        results.append(
            _syntax_item(
                "import",
                target_name,
                node,
                target_node,
                source,
                alias=target_alias,
                imported_name=bound_name,
            )
        )
    return results


def _javascript_import_syntax(
    node: Node,
    source: bytes,
) -> list[ParsedRelationshipSyntax]:
    source_node = node.child_by_field_name("source")
    if source_node is None:
        return []
    module_name = _string_value(source_node, source)
    clause = next(
        (child for child in node.named_children if child.type == "import_clause"),
        None,
    )
    if clause is None:
        return [
            _syntax_item("import", module_name, node, source_node, source)
        ]

    bindings: list[tuple[Node, str | None, str | None]] = []
    for child in clause.named_children:
        if child.type == "identifier":
            name = _node_text(child, source)
            bindings.append((child, "default", name))
        elif child.type == "namespace_import":
            alias_node = child.named_children[-1] if child.named_children else child
            bindings.append((child, "*", _node_text(alias_node, source)))
        elif child.type == "named_imports":
            for specifier in child.named_children:
                imported_node = specifier.child_by_field_name("name")
                alias_node = specifier.child_by_field_name("alias")
                if imported_node is None:
                    continue
                imported_name = _node_text(imported_node, source)
                alias = (
                    _node_text(alias_node, source)
                    if alias_node is not None
                    else imported_name
                )
                bindings.append((specifier, imported_name, alias))

    if not bindings:
        return [
            _syntax_item("import", module_name, node, source_node, source)
        ]
    return [
        _syntax_item(
            "import",
            module_name,
            node,
            binding_node,
            source,
            alias=alias,
            imported_name=imported_name,
        )
        for binding_node, imported_name, alias in bindings
    ]


def _import_syntax(
    node: Node,
    language: str,
    source: bytes,
) -> list[ParsedRelationshipSyntax]:
    if language == "python":
        return _python_import_syntax(node, source)
    if language in {"javascript", "typescript"}:
        return _javascript_import_syntax(node, source)
    target_node = next(iter(node.named_children), None)
    if target_node is None:
        return []
    target_name = _expression_name(target_node, source)
    return [
        _syntax_item(
            "import",
            target_name,
            node,
            target_node,
            source,
            imported_name=(
                target_name.rsplit(".", 1)[-1]
                if language == "java" and not target_name.endswith(".*")
                else None
            ),
        )
    ]


def _call_syntax(node: Node, source: bytes) -> ParsedRelationshipSyntax | None:
    function_node = node.child_by_field_name("function")
    if function_node is None and node.type == "method_invocation":
        function_node = node.child_by_field_name("name")
    if function_node is None and node.type == "object_creation_expression":
        function_node = node.child_by_field_name("type")
    if function_node is None and node.type == "new_expression":
        function_node = node.child_by_field_name("constructor")
    if function_node is None:
        return None

    receiver_node = None
    if function_node.type in {"attribute", "member_expression"}:
        receiver_node = function_node.child_by_field_name("object")
        target_node = (
            function_node.child_by_field_name("attribute")
            or function_node.child_by_field_name("property")
        )
    elif node.type == "method_invocation":
        receiver_node = node.child_by_field_name("object")
        target_node = function_node
    else:
        target_node = function_node

    if target_node is None:
        return None
    receiver = (
        _expression_name(receiver_node, source)
        if receiver_node is not None
        else None
    )
    return _syntax_item(
        "call",
        _expression_name(target_node, source),
        node,
        target_node,
        source,
        receiver=receiver,
    )


def _inheritance_syntax(
    class_node: Node,
    language: str,
    source: bytes,
) -> list[ParsedRelationshipSyntax]:
    clauses: list[Node] = []
    if language == "python":
        argument_list = next(
            (
                child
                for child in class_node.named_children
                if child.type == "argument_list"
            ),
            None,
        )
        if argument_list is not None:
            clauses.extend(
                child
                for child in argument_list.named_children
                if child.type not in {"keyword_argument", "dictionary_splat"}
            )
    elif language == "java":
        clauses.extend(
            child
            for child in class_node.named_children
            if child.type in {"superclass", "super_interfaces", "extends_interfaces"}
        )
    else:
        pending = list(class_node.named_children)
        while pending:
            child = pending.pop()
            if child.type in {
                "extends_clause",
                "implements_clause",
                "extends_type_clause",
            }:
                clauses.extend(child.named_children)
            elif child.id != class_node.id and child.type in {
                "class_definition",
                "class_declaration",
                "class_expression",
                "interface_declaration",
            }:
                continue
            else:
                pending.extend(reversed(child.named_children))

    targets: list[Node] = []
    for clause in clauses:
        if clause.type in {"superclass", "super_interfaces", "extends_interfaces"}:
            pending = list(clause.named_children)
            while pending:
                child = pending.pop()
                if child.type == "type_list":
                    pending.extend(reversed(child.named_children))
                else:
                    targets.append(child)
        elif clause.type == "keyword_argument":
            continue
        else:
            targets.append(clause)

    return [
        _syntax_item(
            "inherits",
            _expression_name(target, source),
            target,
            target,
            source,
        )
        for target in targets
        if target.type not in {"comment", "type_arguments"}
    ]


_DECLARATION_NODE_TYPES = frozenset(
    {
        "class_definition",
        "class_declaration",
        "class_expression",
        "interface_declaration",
        "function_definition",
        "function_declaration",
        "generator_function_declaration",
        "method_declaration",
        "method_definition",
        "method_signature",
    }
)
_IMPORT_NODE_TYPES = frozenset(
    {
        "import_statement",
        "import_from_statement",
        "import_declaration",
    }
)
_CALL_NODE_TYPES = frozenset(
    {
        "call",
        "call_expression",
        "method_invocation",
        "new_expression",
        "object_creation_expression",
    }
)
_PARAMETER_NODE_TYPES = frozenset(
    {
        "formal_parameter",
        "optional_parameter",
        "parameter",
        "required_parameter",
        "typed_parameter",
    }
)


def _binding_syntax(root: Node, source: bytes) -> list[ParsedRelationshipSyntax]:
    results: list[ParsedRelationshipSyntax] = []
    for node in _walk_nodes(root):
        bindings: list[Node] = []
        if node.type == "variable_declarator":
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                bindings.append(name_node)
        elif node.type in {"parameters", "formal_parameters"}:
            for parameter in node.named_children:
                pattern = (
                    parameter.child_by_field_name("name")
                    or parameter.child_by_field_name("pattern")
                    or parameter.child_by_field_name("left")
                )
                if pattern is not None:
                    bindings.append(pattern)
                elif parameter.type == "identifier":
                    bindings.append(parameter)
                elif parameter.type in {
                    "dictionary_splat_pattern",
                    "list_splat_pattern",
                    "rest_pattern",
                }:
                    bindings.extend(
                        child
                        for child in parameter.named_children
                        if child.type == "identifier"
                    )
        elif node.type in {"assignment", "augmented_assignment"}:
            left_node = node.child_by_field_name("left")
            if left_node is not None and left_node.type == "identifier":
                bindings.append(left_node)
        elif node.type in _PARAMETER_NODE_TYPES:
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                bindings.append(name_node)
            elif node.type == "parameter":
                bindings.extend(
                    child for child in node.named_children if child.type == "identifier"
                )

        for binding in bindings:
            results.append(
                _syntax_item(
                    "binding",
                    _node_text(binding, source),
                    binding,
                    binding,
                    source,
                )
            )
    return results


def _reference_syntax(
    root: Node,
    source: bytes,
    relationship_syntax: list[ParsedRelationshipSyntax],
) -> list[ParsedRelationshipSyntax]:
    results: list[ParsedRelationshipSyntax] = []
    excluded_ranges = [
        (item.target_start_byte, item.target_end_byte)
        for item in relationship_syntax
        if item.kind in {"call", "inherits", "import"}
    ]
    for node in _walk_nodes(root):
        if node.type not in {"identifier", "type_identifier"}:
            continue
        if any(start <= node.start_byte < end for start, end in excluded_ranges):
            continue
        parent = node.parent
        if parent is None:
            continue
        ancestor = parent
        inside_import = False
        while ancestor is not None:
            if ancestor.type in _IMPORT_NODE_TYPES:
                inside_import = True
                break
            ancestor = ancestor.parent
        if inside_import:
            continue
        if parent.type in _IMPORT_NODE_TYPES | _CALL_NODE_TYPES:
            continue
        if parent.type in {"attribute", "member_expression"} and node in {
            parent.child_by_field_name("attribute"),
            parent.child_by_field_name("property"),
        }:
            continue
        field_name = None
        for index, child in enumerate(parent.children):
            if child.id == node.id:
                field_name = parent.field_name_for_child(index)
                break
        if field_name == "name" and parent.type in _DECLARATION_NODE_TYPES:
            continue
        if parent.type in (
            {"variable_declarator", "parameters", "formal_parameters"}
            | _PARAMETER_NODE_TYPES
        ):
            if field_name in {"name", "pattern", "left", None}:
                continue
        if parent.type in {"class_definition", "class_declaration", "interface_declaration"}:
            if field_name == "name":
                continue
        text = _node_text(node, source)
        results.append(
            _syntax_item("reference", text, node, node, source)
        )
    return results


def _relationship_syntax(
    root: Node,
    language: str,
    source: bytes,
) -> list[ParsedRelationshipSyntax]:
    results: list[ParsedRelationshipSyntax] = []
    for node in _walk_nodes(root):
        if node.type in _IMPORT_NODE_TYPES:
            results.extend(_import_syntax(node, language, source))
        elif node.type in _CALL_NODE_TYPES:
            call = _call_syntax(node, source)
            if call is not None:
                results.append(call)
        elif node.type in {
            "class_definition",
            "class_declaration",
            "class_expression",
            "interface_declaration",
        }:
            results.extend(_inheritance_syntax(node, language, source))
    results.extend(_reference_syntax(root, source, results))
    results.extend(_binding_syntax(root, source))
    return results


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
    relationship_syntax = _relationship_syntax(tree.root_node, language, source)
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
        relationship_syntax=relationship_syntax,
    )
