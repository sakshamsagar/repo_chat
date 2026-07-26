"""
Wraps ChromaDB (local, free, persistent vector DB) + sentence-transformers
(local, free, CPU embeddings) so we can semantically search all the chunks
produced by ingest.py.
"""
import chromadb
from sentence_transformers import SentenceTransformer

_embedder = None


def _get_embedder():
    global _embedder
    if _embedder is None:
        # Small, fast, good-quality free model. Runs on CPU.
        _embedder = SentenceTransformer("all-MiniLM-L6-v2")
    return _embedder


class RepoVectorStore:
    def __init__(self, collection_name: str = "repo_chunks", persist_dir: str = None):
        if persist_dir:
            self.client = chromadb.PersistentClient(path=persist_dir)
        else:
            self.client = chromadb.EphemeralClient()
        try:
            self.client.delete_collection(collection_name)
        except Exception:
            pass
        self.collection = self.client.create_collection(collection_name)

    def add_chunks(self, chunks: list, batch_size: int = 64):
        """chunks: list of {"text": str, "metadata": dict}"""
        embedder = _get_embedder()
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i:i + batch_size]
            texts = [c["text"] for c in batch]
            ids = [f"chunk_{i + j}" for j in range(len(batch))]
            metadatas = [c["metadata"] for c in batch]
            embeddings = embedder.encode(texts, show_progress_bar=False).tolist()
            self.collection.add(
                ids=ids, embeddings=embeddings, documents=texts, metadatas=metadatas
            )

    def search(self, query: str, top_k: int = 6) -> list:
        embedder = _get_embedder()
        query_embedding = embedder.encode([query]).tolist()
        results = self.collection.query(query_embeddings=query_embedding, n_results=top_k)
        hits = []
        for doc, meta, dist in zip(
            results["documents"][0], results["metadatas"][0], results["distances"][0]
        ):
            hits.append({"text": doc, "metadata": meta, "distance": dist})
        return hits

    def get_all_chunks(self) -> list:
        """Returns every chunk currently stored, unfiltered."""
        results = self.collection.get()
        hits = []
        for doc, meta in zip(results["documents"], results["metadatas"]):
            hits.append({"text": doc, "metadata": meta})
        return hits