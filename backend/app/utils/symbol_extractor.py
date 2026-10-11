from __future__ import annotations

from tree_sitter import Node

from app.schema.parser import ClassSymbol, FunctionSymbol


class SymbolExtractor:
    def extract(self, root: Node, source: bytes) -> dict[str, list]:
        functions: list[FunctionSymbol] = []
        classes: list[ClassSymbol] = []
        self._walk(root, source, functions, classes, current_class=None)
        return {"functions": functions, "classes": classes}

    def _walk(
        self,
        node: Node,
        source: bytes,
        functions: list[FunctionSymbol],
        classes: list[ClassSymbol],
        current_class: str | None,
    ) -> None:
        if node.type == "class_definition":
            class_symbol = self._extract_class(node, source)
            classes.append(class_symbol)
            current_class = class_symbol.name
        elif node.type == "function_definition":
            function = self._extract_function(node, source, current_class)
            functions.append(function)
            if current_class:
                for class_symbol in classes:
                    if class_symbol.name == current_class:
                        class_symbol.methods.append(function.name)

        for child in node.children:
            self._walk(child, source, functions, classes, current_class)

    @staticmethod
    def _extract_class(node: Node, source: bytes) -> ClassSymbol:
        name = next(
            (
                source[child.start_byte : child.end_byte].decode()
                for child in node.children
                if child.type == "identifier"
            ),
            "",
        )
        return ClassSymbol(
            name=name,
            methods=[],
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
        )

    @staticmethod
    def _extract_function(
        node: Node,
        source: bytes,
        class_name: str | None,
    ) -> FunctionSymbol:
        name = ""
        parameters: list[str] = []
        for child in node.children:
            if child.type == "identifier":
                name = source[child.start_byte : child.end_byte].decode()
            elif child.type == "parameters":
                parameters.extend(
                    source[parameter.start_byte : parameter.end_byte].decode()
                    for parameter in child.children
                    if parameter.type == "identifier"
                )
        return FunctionSymbol(
            name=name,
            class_name=class_name,
            parameters=parameters,
            start_line=node.start_point[0] + 1,
            end_line=node.end_point[0] + 1,
        )
