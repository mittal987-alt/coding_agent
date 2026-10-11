from pydantic import BaseModel, Field


class IndexedFile(BaseModel):
    path: str
    language: str
    sha256: str
    size: int
    lines: int
    modified: float
    indexed: bool = False


class FileIndex(BaseModel):
    files: dict[str, IndexedFile] = Field(default_factory=dict)

    def add(self, file: IndexedFile) -> None:
        self.files[file.path] = file

    def get(self, path: str) -> IndexedFile | None:
        return self.files.get(path)

    def count(self) -> int:
        return len(self.files)

    def search(self, keyword: str) -> list[IndexedFile]:
        needle = keyword.casefold()
        return [
            file
            for path, file in self.files.items()
            if needle in path.casefold()
        ]

    def neighbor_chunks(self, file: str, line: int) -> list:
        return []