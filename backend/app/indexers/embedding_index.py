class EmbeddingRecord:

    id: str

    chunk: str

    symbol: str

    file: str



    vector: list[float]



class EmbeddingIndex:

    def __init__(self):
        self.vectors = {}
        self.chunks = {}
        self.symbol_chunks = {}

    def add(self, chunk, symbol_id: str | None = None) -> None:
        self.chunks[chunk.id] = chunk
        if symbol_id is not None:
            self.symbol_chunks[symbol_id] = chunk

    def count(self) -> int:
        return len(self.chunks)

    def chunk_for_symbol(self, symbol_id: str):
        return self.symbol_chunks.get(symbol_id)