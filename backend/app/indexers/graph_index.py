class GraphIndex:

    def __init__(self):

        self.dependencies = None

        self.calls = None

        self.knowledge = None

    def degree(self, symbol: str) -> int:
        return 0

    def neighbors(self, symbol: str) -> list[str]:
        return []

    def class_context(self, symbol: str) -> list:
        return []

    def called_functions(self, symbol: str) -> list:
        return []

    def callers(self, symbol: str) -> list[str]:
        return []

    def callees(self, symbol: str) -> list[str]:
        return []

    def import_context(self, file: str) -> list:
        return []

    def imports(self, file: str) -> list[str]:
        return []

    def imported_by(self, file: str) -> list[str]:
        return []

    def inheritance(self, class_name: str) -> list[str]:
        return []