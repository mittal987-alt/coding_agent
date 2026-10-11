class VectorRetriever:

    def __init__(
        self,
        retriever,
    ):

        self.retriever = retriever

    def retrieve(
        self,
        query: str,
        top_k: int = 15,
    ):

        return self.retriever.retrieve(
            query,
            top_k,
        )


class KeywordVectorRetriever:
    """In-memory lexical fallback used when no vector database is configured."""

    def __init__(self, repository=None):
        self.repository = repository

    def for_repository(self, repository):
        return KeywordVectorRetriever(repository)

    def retrieve(self, query: str, top_k: int = 15):
        if self.repository is None:
            raise RuntimeError("A repository index is required for keyword retrieval.")

        from app.retrieval.models import RetrievalResult, RetrievalSource

        terms = {term.casefold() for term in query.split() if term}
        scored = []
        for chunk in self.repository.embeddings.chunks.values():
            content_terms = set(chunk.content.casefold().split())
            score = len(terms & content_terms)
            if score:
                scored.append(
                    RetrievalResult(
                        chunk=chunk,
                        score=float(score),
                        source=RetrievalSource.VECTOR,
                    )
                )
        scored.sort(key=lambda result: result.score, reverse=True)
        return scored[:top_k]