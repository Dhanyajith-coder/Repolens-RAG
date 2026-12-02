"""Extract repository-wide relationships from sanitized source metadata."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
import hashlib
import json
import posixpath
from pathlib import PurePosixPath

from analysis.ast_parser import (
    ASTParseResult,
    ParsedRelationshipSyntax,
    ParsedStructure,
    parse_source,
)
from analysis.symbol_extractor import SymbolRecord
from ingestion.file_content_extractor import ExtractedFileContent

_RELATIONSHIP_TYPES = frozenset(
    {"calls", "contains", "imports", "inherits", "references"}
)
_CONFIDENCE_VALUES = frozenset({"ambiguous", "resolved", "unresolved"})
_SYMBOL_TYPES = frozenset({"class", "function", "interface", "method", "module"})
_CALLABLE_TYPES = frozenset({"class", "function", "method"})
_MODULE_EXTENSIONS = (
    ".py",
    ".pyi",
    ".java",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".ts",
    ".tsx",
    ".mts",
    ".cts",
)


@dataclass(frozen=True, slots=True)
class RelationshipRecord:
    """One edge using Team 2's relationships.jsonl fields."""

    relationship_id: str
    repo_id: str
    commit_sha: str
    source_symbol_id: str
    target_symbol_id: str | None
    relationship_type: str
    confidence: str


@dataclass(frozen=True, slots=True)
class _ImportBinding:
    file_path: str
    alias: str
    owner: SymbolRecord
    module_targets: tuple[SymbolRecord, ...]
    symbol_targets: tuple[SymbolRecord, ...]
    imported_name: str | None


@dataclass(frozen=True, slots=True)
class _FileParse:
    extracted_file: ExtractedFileContent
    result: ASTParseResult
    symbols: tuple[SymbolRecord, ...]
    module_symbol: SymbolRecord
    symbol_for_structure: dict[tuple[str, str, int, int], SymbolRecord]


def _normalized_path(path: str) -> str:
    return posixpath.normpath(path.replace("\\", "/"))


def _validate_inputs(
    extracted_files: Sequence[ExtractedFileContent],
    symbols: Sequence[SymbolRecord],
    repo_id: str,
    commit_sha: str,
) -> tuple[dict[str, ExtractedFileContent], str, str] | None:
    if not isinstance(repo_id, str) or not repo_id.strip():
        raise ValueError("repo_id must be a non-empty string.")
    if not isinstance(commit_sha, str) or not commit_sha.strip():
        raise ValueError("commit_sha must be a non-empty string.")
    if isinstance(extracted_files, (str, bytes)) or not isinstance(
        extracted_files, Sequence
    ):
        raise TypeError("extracted_files must be a sequence of ExtractedFileContent.")
    if isinstance(symbols, (str, bytes)) or not isinstance(symbols, Sequence):
        raise TypeError("symbols must be a sequence of SymbolRecord.")
    if any(not isinstance(item, ExtractedFileContent) for item in extracted_files):
        raise TypeError("extracted_files must contain only ExtractedFileContent objects.")
    if any(not isinstance(item, SymbolRecord) for item in symbols):
        raise TypeError("symbols must contain only SymbolRecord objects.")

    files_by_path: dict[str, ExtractedFileContent] = {}
    for extracted_file in extracted_files:
        if not isinstance(extracted_file.path, str) or not extracted_file.path.strip():
            raise ValueError("Extracted files must have a non-empty path.")
        if not isinstance(extracted_file.content, str):
            raise TypeError("Extracted file content must be a string.")
        if not isinstance(extracted_file.commit_sha, str) or not isinstance(
            extracted_file.blob_sha, str
        ):
            raise ValueError("Extracted files must have commit and blob SHAs.")
        path = _normalized_path(extracted_file.path)
        if path in files_by_path:
            raise ValueError(f"Duplicate extracted file path: {path}")
        if not extracted_file.commit_sha.strip() or not extracted_file.blob_sha.strip():
            raise ValueError("Extracted files must have commit and blob SHAs.")
        files_by_path[path] = extracted_file

    if any(item.commit_sha != commit_sha for item in extracted_files):
        raise ValueError("All extracted files must belong to the requested commit.")
    if any(symbol.repo_id != repo_id for symbol in symbols):
        raise ValueError("All symbol records must match the requested repository.")
    if any(symbol.commit_sha != commit_sha for symbol in symbols):
        raise ValueError("All symbol records must match the requested commit.")
    if not symbols:
        return None

    seen_ids: set[str] = set()
    for symbol in symbols:
        for field_name in (
            "symbol_id",
            "repo_id",
            "commit_sha",
            "blob_sha",
            "file_path",
            "symbol_name",
            "qualified_name",
        ):
            value = getattr(symbol, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Symbol {field_name} must be a non-empty string.")
        for field_name in ("start_line", "end_line"):
            value = getattr(symbol, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"Symbol {field_name} must be a positive integer.")
        if symbol.end_line < symbol.start_line:
            raise ValueError("Symbol end_line must not precede start_line.")
        if symbol.symbol_id in seen_ids:
            raise ValueError(f"Duplicate symbol ID: {symbol.symbol_id}")
        seen_ids.add(symbol.symbol_id)
        if symbol.symbol_type not in _SYMBOL_TYPES:
            raise ValueError(f"Unsupported symbol type: {symbol.symbol_type}")
        if not symbol.symbol_name.strip() or not symbol.qualified_name.strip():
            raise ValueError("Symbols must have non-empty names.")
        file_path = _normalized_path(symbol.file_path)
        extracted_file = files_by_path.get(file_path)
        if extracted_file is None:
            raise ValueError(f"No extracted source supplied for symbol file: {file_path}")
        if extracted_file.blob_sha != symbol.blob_sha:
            raise ValueError(f"Blob SHA mismatch for symbol file: {file_path}")

    return files_by_path, repo_id, commit_sha


def _structure_key(node: ParsedStructure) -> tuple[str, str, int, int]:
    return (
        node.kind,
        node.symbol_name or "",
        node.start_line,
        node.end_line,
    )


def _prepare_files(
    files_by_path: dict[str, ExtractedFileContent],
    symbols: Sequence[SymbolRecord],
) -> dict[str, _FileParse]:
    symbols_by_path: dict[str, list[SymbolRecord]] = defaultdict(list)
    for symbol in symbols:
        symbols_by_path[_normalized_path(symbol.file_path)].append(symbol)

    prepared: dict[str, _FileParse] = {}
    for path, extracted_file in files_by_path.items():
        file_symbols = tuple(symbols_by_path.get(path, ()))
        parse_result = parse_source(path, extracted_file.content)
        if parse_result.language is None:
            continue
        module_symbols = [
            symbol for symbol in file_symbols if symbol.symbol_type == "module"
        ]
        if not module_symbols:
            continue
        module_symbol = module_symbols[0]
        symbol_for_structure = {
            (
                symbol.symbol_type,
                symbol.symbol_name,
                symbol.start_line,
                symbol.end_line,
            ): symbol
            for symbol in file_symbols
            if symbol.symbol_type != "module"
        }
        prepared[path] = _FileParse(
            extracted_file=extracted_file,
            result=parse_result,
            symbols=file_symbols,
            module_symbol=module_symbol,
            symbol_for_structure=symbol_for_structure,
        )
    return prepared


def _record_for_node(
    node: ParsedStructure,
    file_parse: _FileParse,
) -> SymbolRecord | None:
    return file_parse.symbol_for_structure.get(_structure_key(node))


def _owner_for_offset(
    offset: int,
    file_parse: _FileParse,
) -> SymbolRecord:
    containing = [
        node
        for node in file_parse.result.nodes
        if node.kind in _SYMBOL_TYPES - {"module"}
        and node.start_byte <= offset < node.end_byte
    ]
    containing.sort(key=lambda node: node.end_byte - node.start_byte)
    for node in containing:
        record = _record_for_node(node, file_parse)
        if record is not None:
            return record
    return file_parse.module_symbol


def _module_indexes(
    prepared: dict[str, _FileParse],
) -> tuple[dict[str, list[SymbolRecord]], dict[str, list[SymbolRecord]]]:
    by_name: dict[str, list[SymbolRecord]] = defaultdict(list)
    by_path: dict[str, list[SymbolRecord]] = defaultdict(list)
    for path, file_parse in prepared.items():
        module = file_parse.module_symbol
        by_name[module.qualified_name].append(module)
        by_path[path].append(module)
        by_path[posixpath.splitext(path)[0]].append(module)
    return by_name, by_path


def _resolve_module_name(
    name: str,
    importer: _FileParse,
    module_by_name: dict[str, list[SymbolRecord]],
    module_by_path: dict[str, list[SymbolRecord]],
) -> list[SymbolRecord]:
    target = name.strip().strip("\"'")
    if not target:
        return []

    module_name = target
    if target.startswith("."):
        dots = len(target) - len(target.lstrip("."))
        suffix = target[dots:].replace("/", ".")
        current_parts = importer.module_symbol.qualified_name.split(".")
        is_package_initializer = (
            PurePosixPath(_normalized_path(importer.extracted_file.path)).stem
            == "__init__"
        )
        package_parts = current_parts if is_package_initializer else current_parts[:-1]
        up_count = max(0, dots - 1)
        if up_count:
            package_parts = package_parts[: max(0, len(package_parts) - up_count)]
        module_name = ".".join(part for part in (*package_parts, suffix) if part)

    matches = list(module_by_name.get(module_name, ()))
    if matches:
        return matches

    path_target = target
    if target.startswith("."):
        path_target = posixpath.normpath(
            posixpath.join(
                posixpath.dirname(_normalized_path(importer.extracted_file.path)),
                target,
            )
        )
    elif "/" not in target and "\\" not in target:
        path_target = target.replace(".", "/")
    else:
        path_target = target.replace("\\", "/")

    candidates = [path_target]
    if posixpath.splitext(path_target)[1] not in _MODULE_EXTENSIONS:
        candidates.extend(path_target + extension for extension in _MODULE_EXTENSIONS)
        candidates.extend(
            posixpath.join(path_target, "index" + extension)
            for extension in _MODULE_EXTENSIONS
        )
        candidates.append(posixpath.join(path_target, "__init__.py"))
    resolved: list[SymbolRecord] = []
    for candidate in candidates:
        resolved.extend(module_by_path.get(_normalized_path(candidate), ()))
        resolved.extend(module_by_path.get(posixpath.splitext(candidate)[0], ()))
    return _unique_symbols(resolved)


def _unique_symbols(symbols: Sequence[SymbolRecord]) -> list[SymbolRecord]:
    unique: dict[str, SymbolRecord] = {}
    for symbol in symbols:
        unique[symbol.symbol_id] = symbol
    return list(unique.values())


def _symbols_in_module(
    module_targets: Sequence[SymbolRecord],
    name: str,
    prepared: dict[str, _FileParse],
) -> list[SymbolRecord]:
    matches: list[SymbolRecord] = []
    for module in module_targets:
        file_parse = prepared.get(_normalized_path(module.file_path))
        if file_parse is None:
            continue
        matches.extend(
            symbol
            for symbol in file_parse.symbols
            if symbol.symbol_type != "module" and symbol.symbol_name == name
        )
    return _unique_symbols(matches)


def _resolve_import(
    syntax: ParsedRelationshipSyntax,
    importer: _FileParse,
    module_by_name: dict[str, list[SymbolRecord]],
    module_by_path: dict[str, list[SymbolRecord]],
    prepared: dict[str, _FileParse],
    all_symbols_by_name: dict[str, list[SymbolRecord]],
) -> tuple[list[SymbolRecord], list[SymbolRecord]]:
    module_targets = _resolve_module_name(
        syntax.target_name,
        importer,
        module_by_name,
        module_by_path,
    )
    symbol_targets: list[SymbolRecord] = []
    if syntax.imported_name and syntax.imported_name != "*":
        symbol_targets = _symbols_in_module(
            module_targets,
            syntax.imported_name,
            prepared,
        )
        if not module_targets and importer.result.language == "java":
            symbol_targets = [
                symbol
                for symbol in all_symbols_by_name.get(syntax.imported_name, ())
                if symbol.symbol_type in {"class", "interface"}
            ]
    if symbol_targets:
        return _unique_symbols(symbol_targets), module_targets

    return module_targets, module_targets


def _relationship_id(
    repo_id: str,
    commit_sha: str,
    source_symbol_id: str,
    target_symbol_id: str | None,
    relationship_type: str,
    confidence: str,
) -> str:
    identity = {
        "version": "repolens-relationship-v1",
        "repo_id": repo_id,
        "commit_sha": commit_sha,
        "source_symbol_id": source_symbol_id,
        "target_symbol_id": target_symbol_id,
        "relationship_type": relationship_type,
        "confidence": confidence,
    }
    canonical_identity = json.dumps(
        identity,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical_identity).hexdigest()


def _make_relationship(
    repo_id: str,
    commit_sha: str,
    source: SymbolRecord,
    target: SymbolRecord | None,
    relationship_type: str,
    confidence: str,
) -> RelationshipRecord:
    if relationship_type not in _RELATIONSHIP_TYPES:
        raise ValueError(f"Unsupported relationship type: {relationship_type}")
    if confidence not in _CONFIDENCE_VALUES:
        raise ValueError(f"Unsupported relationship confidence: {confidence}")
    return RelationshipRecord(
        relationship_id=_relationship_id(
            repo_id,
            commit_sha,
            source.symbol_id,
            target.symbol_id if target is not None else None,
            relationship_type,
            confidence,
        ),
        repo_id=repo_id,
        commit_sha=commit_sha,
        source_symbol_id=source.symbol_id,
        target_symbol_id=target.symbol_id if target is not None else None,
        relationship_type=relationship_type,
        confidence=confidence,
    )


def _append_edges(
    edges: dict[tuple[str, str | None, str, str], RelationshipRecord],
    repo_id: str,
    commit_sha: str,
    source: SymbolRecord,
    candidates: Sequence[SymbolRecord],
    relationship_type: str,
) -> None:
    targets = _unique_symbols(candidates)
    if not targets:
        record = _make_relationship(
            repo_id,
            commit_sha,
            source,
            None,
            relationship_type,
            "unresolved",
        )
        edges[
            (
                record.source_symbol_id,
                record.target_symbol_id,
                record.relationship_type,
                record.confidence,
            )
        ] = record
        return

    confidence = "resolved" if len(targets) == 1 else "ambiguous"
    for target in targets:
        record = _make_relationship(
            repo_id,
            commit_sha,
            source,
            target,
            relationship_type,
            confidence,
        )
        edges[
            (
                record.source_symbol_id,
                record.target_symbol_id,
                record.relationship_type,
                record.confidence,
            )
        ] = record


def _class_for_owner(
    owner: SymbolRecord,
    symbols: Sequence[SymbolRecord],
) -> SymbolRecord | None:
    class_symbols = [
        symbol
        for symbol in symbols
        if symbol.symbol_type in {"class", "interface"}
        and _normalized_path(symbol.file_path) == _normalized_path(owner.file_path)
        and owner.qualified_name.startswith(symbol.qualified_name + ".")
    ]
    return max(class_symbols, key=lambda symbol: len(symbol.qualified_name), default=None)


def _method_candidates(
    class_symbol: SymbolRecord,
    method_name: str,
    symbols: Sequence[SymbolRecord],
) -> list[SymbolRecord]:
    return [
        symbol
        for symbol in symbols
        if symbol.symbol_type == "method"
        and symbol.symbol_name == method_name
        and symbol.qualified_name.startswith(class_symbol.qualified_name + ".")
    ]


def _eligible_scope(
    binding_owner: SymbolRecord,
    use_owner: SymbolRecord,
) -> bool:
    if binding_owner.symbol_type == "module":
        return _normalized_path(binding_owner.file_path) == _normalized_path(
            use_owner.file_path
        )
    return (
        _normalized_path(binding_owner.file_path)
        == _normalized_path(use_owner.file_path)
        and (
            binding_owner.qualified_name == use_owner.qualified_name
            or use_owner.qualified_name.startswith(binding_owner.qualified_name + ".")
        )
    )


def _call_targets(
    syntax: ParsedRelationshipSyntax,
    owner: SymbolRecord,
    file_path: str,
    symbols: Sequence[SymbolRecord],
    bindings: Sequence[_ImportBinding],
    local_names: dict[str, list[tuple[SymbolRecord, str]]],
    prepared: dict[str, _FileParse],
) -> list[SymbolRecord]:
    name = syntax.target_name.rsplit(".", 1)[-1]
    applicable_bindings = [
        binding
        for binding in bindings
        if binding.file_path == file_path
        and binding.alias == syntax.target_name
        and _eligible_scope(binding.owner, owner)
    ]
    if applicable_bindings:
        candidates: list[SymbolRecord] = []
        for binding in applicable_bindings:
            if binding.imported_name:
                candidates.extend(
                    symbol
                    for symbol in binding.symbol_targets
                    if symbol.symbol_type in _CALLABLE_TYPES
                )
                if not binding.symbol_targets:
                    candidates.extend(
                        _symbols_in_module(
                            binding.module_targets,
                            binding.imported_name,
                            prepared,
                        )
                    )
            else:
                candidates.extend(
                    symbol
                    for symbol in binding.symbol_targets
                    if symbol.symbol_type in _CALLABLE_TYPES
                )
        if candidates:
            return _unique_symbols(candidates)
        return []

    if syntax.receiver and syntax.receiver.casefold() in {"self", "this"}:
        class_symbol = _class_for_owner(owner, symbols)
        if class_symbol is not None:
            return _method_candidates(class_symbol, name, symbols)

    if syntax.receiver:
        alias_bindings = [
            binding
            for binding in bindings
            if binding.file_path == file_path
            and binding.alias == syntax.receiver
            and _eligible_scope(binding.owner, owner)
        ]
        imported_targets: list[SymbolRecord] = []
        for binding in alias_bindings:
            imported_targets.extend(
                symbol
                for symbol in binding.symbol_targets
                if symbol.symbol_type in {"class", "interface"}
            )
            imported_targets.extend(binding.module_targets)
        if alias_bindings and not imported_targets:
            return []
        for imported in _unique_symbols(imported_targets):
            if imported.symbol_type in {"class", "interface"}:
                methods = _method_candidates(imported, name, symbols)
            else:
                methods = _symbols_in_module([imported], name, prepared)
                methods = [
                    symbol
                    for symbol in methods
                    if symbol.symbol_type in _CALLABLE_TYPES
                ]
            if methods:
                return _unique_symbols(methods)

    shadowed = _scope_matches_binding(
        syntax.target_name,
        owner,
        file_path,
        local_names,
    )
    if shadowed:
        return []

    candidates = [
        symbol
        for symbol in symbols
        if symbol.symbol_name == name and symbol.symbol_type in _CALLABLE_TYPES
    ]
    if "." in syntax.target_name:
        qualified_matches = [
            symbol
            for symbol in candidates
            if symbol.qualified_name == syntax.target_name
            or symbol.qualified_name.endswith("." + syntax.target_name)
        ]
        if qualified_matches:
            return _unique_symbols(qualified_matches)

    same_file = [
        symbol
        for symbol in candidates
        if _normalized_path(symbol.file_path) == file_path
    ]
    if same_file:
        local_scope = [
            symbol
            for symbol in same_file
            if owner.qualified_name.startswith(
                symbol.qualified_name.rsplit(".", 1)[0] + "."
            )
            or symbol.qualified_name.rsplit(".", 1)[0]
            == owner.qualified_name.rsplit(".", 1)[0]
        ]
        return _unique_symbols(local_scope or same_file)
    return _unique_symbols(candidates)


def _local_bindings(
    syntax_nodes: Sequence[ParsedRelationshipSyntax],
    file_parse: _FileParse,
) -> list[tuple[str, SymbolRecord]]:
    bindings: list[tuple[str, SymbolRecord]] = []
    for syntax in syntax_nodes:
        if syntax.kind != "binding":
            continue
        owner = _owner_for_offset(syntax.start_byte, file_parse)
        bindings.append((syntax.target_name, owner))
    return bindings


def _scope_matches_binding(
    name: str,
    owner: SymbolRecord,
    file_path: str,
    local_names: dict[str, list[tuple[SymbolRecord, str]]],
) -> bool:
    return any(
        declaration_file == file_path and _eligible_scope(declaration_owner, owner)
        for declaration_owner, declaration_file in local_names.get(name, ())
    )


def _named_targets(
    name: str,
    owner: SymbolRecord,
    file_path: str,
    symbols: Sequence[SymbolRecord],
    bindings: Sequence[_ImportBinding],
    prepared: dict[str, _FileParse],
) -> list[SymbolRecord]:
    alias_bindings = [
        binding
        for binding in bindings
        if binding.file_path == file_path
        and binding.alias == name
        and _eligible_scope(binding.owner, owner)
    ]
    if alias_bindings:
        targets: list[SymbolRecord] = []
        for binding in alias_bindings:
            targets.extend(binding.symbol_targets)
            if binding.imported_name and not binding.symbol_targets:
                targets.extend(
                    _symbols_in_module(
                        binding.module_targets,
                        binding.imported_name,
                        prepared,
                    )
                )
        if targets:
            return _unique_symbols(targets)
        return []

    simple_name = name.rsplit(".", 1)[-1]
    candidates = [
        symbol
        for symbol in symbols
        if symbol.symbol_name == simple_name and symbol.symbol_type != "module"
    ]
    if "." in name:
        qualified = [
            symbol
            for symbol in candidates
            if symbol.qualified_name == name
            or symbol.qualified_name.endswith("." + name)
        ]
        if qualified:
            return _unique_symbols(qualified)
    same_file = [
        symbol
        for symbol in candidates
        if _normalized_path(symbol.file_path) == file_path
    ]
    return _unique_symbols(same_file or candidates)


def extract_relationships(
    extracted_files: Sequence[ExtractedFileContent],
    symbols: Sequence[SymbolRecord],
    repo_id: str,
    commit_sha: str,
) -> list[RelationshipRecord]:
    """Extract deterministic relationships from one repository commit."""
    validated = _validate_inputs(extracted_files, symbols, repo_id, commit_sha)
    if validated is None:
        return []
    files_by_path, repo_id, commit_sha = validated
    prepared = _prepare_files(files_by_path, symbols)
    if not prepared:
        return []

    all_symbols = list(symbols)
    symbols_by_name: dict[str, list[SymbolRecord]] = defaultdict(list)
    for symbol in all_symbols:
        symbols_by_name[symbol.symbol_name].append(symbol)
    module_by_name, module_by_path = _module_indexes(prepared)
    edges: dict[tuple[str, str | None, str, str], RelationshipRecord] = {}
    import_bindings: list[_ImportBinding] = []
    local_bindings: dict[str, list[tuple[SymbolRecord, str]]] = defaultdict(list)

    for path, file_parse in prepared.items():
        if file_parse.result.has_syntax_errors:
            continue
        local_names = _local_bindings(
            file_parse.result.relationship_syntax,
            file_parse,
        )
        for name, owner in local_names:
            local_bindings[name].append((owner, path))

        for syntax in file_parse.result.relationship_syntax:
            if syntax.kind != "import":
                continue
            source = _owner_for_offset(syntax.start_byte, file_parse)
            targets, module_targets = _resolve_import(
                syntax,
                file_parse,
                module_by_name,
                module_by_path,
                prepared,
                symbols_by_name,
            )
            _append_edges(edges, repo_id, commit_sha, source, targets, "imports")
            alias = syntax.alias
            if alias:
                import_bindings.append(
                    _ImportBinding(
                        file_path=path,
                        alias=alias,
                        owner=source,
                        module_targets=tuple(module_targets),
                        symbol_targets=tuple(targets),
                        imported_name=syntax.imported_name,
                    )
                )

    for path, file_parse in prepared.items():
        if file_parse.result.has_syntax_errors:
            continue
        structures = file_parse.result.nodes
        for node in structures:
            if node.kind != "method":
                continue
            method = _record_for_node(node, file_parse)
            if method is None:
                continue
            class_nodes = [
                candidate
                for candidate in structures
                if candidate.kind in {"class", "interface"}
                and candidate.start_byte <= node.start_byte
                and node.end_byte <= candidate.end_byte
            ]
            class_nodes.sort(key=lambda candidate: candidate.end_byte - candidate.start_byte)
            if class_nodes:
                container = _record_for_node(class_nodes[0], file_parse)
                if container is not None:
                    _append_edges(
                        edges,
                        repo_id,
                        commit_sha,
                        container,
                        [method],
                        "contains",
                    )

        semantic_ranges = [
            (
                syntax.target_start_byte,
                syntax.target_end_byte,
                syntax.kind,
            )
            for syntax in file_parse.result.relationship_syntax
            if syntax.kind in {"call", "inherits", "import"}
        ]
        for syntax in file_parse.result.relationship_syntax:
            if syntax.kind not in {"call", "inherits", "reference"}:
                continue
            owner = _owner_for_offset(syntax.start_byte, file_parse)
            if syntax.kind == "inherits":
                targets = _named_targets(
                    syntax.target_name,
                    owner,
                    path,
                    all_symbols,
                    import_bindings,
                    prepared,
                )
                _append_edges(
                    edges,
                    repo_id,
                    commit_sha,
                    owner,
                    targets,
                    "inherits",
                )
            elif syntax.kind == "call":
                targets = _call_targets(
                    syntax,
                    owner,
                    path,
                    all_symbols,
                    import_bindings,
                    local_bindings,
                    prepared,
                )
                _append_edges(edges, repo_id, commit_sha, owner, targets, "calls")
            else:
                if any(
                    start <= syntax.start_byte < end
                    for start, end, _kind in semantic_ranges
                ):
                    continue
                if _scope_matches_binding(
                    syntax.target_name, owner, path, local_bindings
                ):
                    continue
                candidates = _named_targets(
                    syntax.target_name,
                    owner,
                    path,
                    all_symbols,
                    import_bindings,
                    prepared,
                )
                candidates = [
                    candidate
                    for candidate in candidates
                    if candidate.symbol_id != owner.symbol_id
                ]
                if candidates:
                    _append_edges(
                        edges,
                        repo_id,
                        commit_sha,
                        owner,
                        candidates,
                        "references",
                    )

    return sorted(
        edges.values(),
        key=lambda edge: (
            edge.relationship_type,
            edge.source_symbol_id,
            edge.target_symbol_id or "",
            edge.confidence,
        ),
    )
