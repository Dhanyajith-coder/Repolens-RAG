"""Tests for Tree-sitter-based AST structure extraction."""

import unittest

from analysis.ast_parser import parse_source


class TestASTParser(unittest.TestCase):
    def test_extracts_python_functions_classes_and_nested_methods(self) -> None:
        source = (
            "import os\n"
            "from collections import Counter\n"
            "class Service:\n"
            "    def run(self):\n"
            "        def nested():\n"
            "            return 1\n"
            "        return nested()\n"
            "def build():\n"
            "    return Service()\n"
        )

        result = parse_source("src/service.py", source)

        self.assertEqual(result.language, "python")
        self.assertFalse(result.has_syntax_errors)
        self.assertEqual(
            [(node.kind, node.symbol_name) for node in result.nodes],
            [
                ("import", "os"),
                ("import", "collections"),
                ("class", "Service"),
                ("method", "run"),
                ("function", "nested"),
                ("function", "build"),
            ],
        )
        self.assertEqual(result.nodes[0].node_type, "import_statement")
        self.assertEqual(result.nodes[1].node_type, "import_from_statement")

    def test_extracts_java_classes_methods_and_imports(self) -> None:
        source = (
            "import java.util.List;\n"
            "class Widget {\n"
            "    void render() {}\n"
            "}\n"
        )

        result = parse_source("src/Widget.java", source)

        self.assertEqual(result.language, "java")
        self.assertFalse(result.has_syntax_errors)
        self.assertEqual(
            [(node.kind, node.symbol_name) for node in result.nodes],
            [
                ("import", "java.util.List"),
                ("class", "Widget"),
                ("method", "render"),
            ],
        )

    def test_extracts_java_and_typescript_interfaces(self) -> None:
        java_source = (
            "public interface Reader {\n"
            "    String read();\n"
            "}\n"
        )
        typescript_source = (
            "export interface Api {\n"
            "    get(): string;\n"
            "}\n"
        )

        java_result = parse_source("src/Reader.java", java_source)
        typescript_result = parse_source("src/api.ts", typescript_source)

        self.assertFalse(java_result.has_syntax_errors)
        self.assertEqual(
            [(node.kind, node.symbol_name) for node in java_result.nodes],
            [("interface", "Reader"), ("method", "read")],
        )
        self.assertFalse(typescript_result.has_syntax_errors)
        self.assertEqual(
            [(node.kind, node.symbol_name) for node in typescript_result.nodes],
            [("interface", "Api"), ("method", "get")],
        )

    def test_extracts_javascript_and_typescript_declarations(self) -> None:
        javascript = (
            "import util from 'utils';\n"
            "class Widget { render() {} }\n"
            "function createWidget() {}\n"
            "const build = () => {};\n"
        )
        typescript = (
            'import { Widget } from "widgets";\n'
            "class Service { run(): void {} }\n"
            "function createService(): Service { return new Service(); }\n"
        )

        js_result = parse_source("src/widget.js", javascript)
        ts_result = parse_source("src/service.ts", typescript)

        self.assertEqual(js_result.language, "javascript")
        self.assertFalse(js_result.has_syntax_errors)
        self.assertEqual(
            [(node.kind, node.symbol_name) for node in js_result.nodes],
            [
                ("import", "utils"),
                ("class", "Widget"),
                ("method", "render"),
                ("function", "createWidget"),
                ("function", "build"),
            ],
        )
        self.assertEqual(ts_result.language, "typescript")
        self.assertFalse(ts_result.has_syntax_errors)
        self.assertEqual(
            [(node.kind, node.symbol_name) for node in ts_result.nodes],
            [
                ("import", "widgets"),
                ("class", "Service"),
                ("method", "run"),
                ("function", "createService"),
            ],
        )

    def test_exposes_relationship_syntax_without_changing_structure_nodes(self) -> None:
        source = (
            "from target import worker as alias\n"
            "class Child(Base):\n"
            "    def run(self):\n"
            "        alias()\n"
            "        return helper\n"
        )

        result = parse_source("src/consumer.py", source)

        self.assertEqual(
            [(node.kind, node.symbol_name) for node in result.nodes],
            [
                ("import", "target"),
                ("class", "Child"),
                ("method", "run"),
            ],
        )
        import_syntax = next(
            item for item in result.relationship_syntax if item.kind == "import"
        )
        self.assertEqual(import_syntax.target_name, "target")
        self.assertEqual(import_syntax.imported_name, "worker")
        self.assertEqual(import_syntax.alias, "alias")
        self.assertTrue(
            any(
                item.kind == "inherits" and item.target_name == "Base"
                for item in result.relationship_syntax
            )
        )
        self.assertTrue(
            any(
                item.kind == "call" and item.target_name == "alias"
                for item in result.relationship_syntax
            )
        )
        self.assertTrue(
            any(
                item.kind == "reference" and item.target_name == "helper"
                for item in result.relationship_syntax
            )
        )
        self.assertEqual(
            [
                item.target_name
                for item in result.relationship_syntax
                if item.kind == "reference"
            ],
            ["helper"],
        )

    def test_preserves_one_based_lines_and_utf8_byte_offsets(self) -> None:
        source = "# café\nclass Café:\n    def run(self):\n        pass\n"

        result = parse_source("unicode.py", source)
        class_node = next(node for node in result.nodes if node.kind == "class")
        method_node = next(node for node in result.nodes if node.kind == "method")
        source_bytes = source.encode("utf-8")

        self.assertEqual(class_node.symbol_name, "Café")
        self.assertEqual((class_node.start_line, class_node.end_line), (2, 4))
        self.assertEqual(class_node.start_byte, len("# café\n".encode("utf-8")))
        self.assertEqual(
            source_bytes[class_node.start_byte : class_node.end_byte],
            "class Café:\n    def run(self):\n        pass".encode("utf-8"),
        )
        self.assertEqual((method_node.start_line, method_node.end_line), (3, 4))
        self.assertEqual(
            source_bytes[method_node.start_byte : method_node.end_byte],
            b"def run(self):\n        pass",
        )

    def test_handles_tsx_with_its_own_grammar(self) -> None:
        result = parse_source("src/App.tsx", "export const App = () => <div />;\n")

        self.assertEqual(result.language, "typescript")
        self.assertFalse(result.has_syntax_errors)
        self.assertEqual(
            [(node.kind, node.symbol_name) for node in result.nodes],
            [("function", "App")],
        )

    def test_returns_a_non_fatal_result_for_unsupported_extensions(self) -> None:
        result = parse_source("README.md", "# documentation\n")

        self.assertIsNone(result.language)
        self.assertEqual(result.nodes, [])
        self.assertFalse(result.has_syntax_errors)
        self.assertEqual(result.error, "Unsupported file extension.")

    def test_reports_syntax_errors_without_raising(self) -> None:
        result = parse_source("broken.py", "def broken(:\n    pass\n")

        self.assertEqual(result.language, "python")
        self.assertTrue(result.has_syntax_errors)
        self.assertEqual(result.error, "Syntax errors detected.")

    def test_empty_supported_file_has_no_structures_or_errors(self) -> None:
        result = parse_source("empty.py", "")

        self.assertEqual(result.language, "python")
        self.assertEqual(result.nodes, [])
        self.assertFalse(result.has_syntax_errors)
        self.assertIsNone(result.error)


if __name__ == "__main__":
    unittest.main()
