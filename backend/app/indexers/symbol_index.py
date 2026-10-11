from dataclasses import dataclass
from enum import Enum


class SymbolKind(str, Enum):
    CLASS = "class"
    FUNCTION = "function"
    METHOD = "method"


@dataclass
class IndexedSymbol:
    id: str
    name: str
    kind: SymbolKind
    file: str


class SymbolIndex:

    def __init__(self):

        self.by_name = {}

        self.by_file = {}

        self.by_kind = {}

    def add(self, symbol: IndexedSymbol) -> None:
        self.by_name.setdefault(symbol.name, []).append(symbol)
        self.by_file.setdefault(symbol.file, []).append(symbol)
        self.by_kind.setdefault(symbol.kind, []).append(symbol)

    def find(self, name: str) -> list[IndexedSymbol]:
        needle = name.casefold()
        return [
            symbol
            for key, symbols in self.by_name.items()
            if needle in key.casefold()
            for symbol in symbols
        ]

    def count(self) -> int:
        return sum(len(symbols) for symbols in self.by_name.values())