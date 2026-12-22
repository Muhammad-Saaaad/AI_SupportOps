import atexit
import base64
import os

import httpx
import numpy as np
from dotenv import load_dotenv
from langchain_core.embeddings import Embeddings
from langchain_qdrant import QdrantVectorStore
from langsmith import traceable
from qdrant_client import QdrantClient

load_dotenv()

TIMING_ONLY = {
    "process_inputs": lambda _: {},
    "process_outputs": lambda _: {},
}


class PerplexityEmbeddings(Embeddings):
    def __init__(self, api_key: str, model: str = "pplx-embed-v1-0.6b", batch_size: int = 32):
        self.api_key = api_key
        self.model = model
        self.batch_size = batch_size
        self.endpoint = "https://api.perplexity.ai/v1/embeddings"

    def _embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start:start + self.batch_size]
            response = _embedding_http_client.post(
                self.endpoint,
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "input": batch,
                    "encoding_format": "base64_int8",
                },
            )
            response.raise_for_status()
            data = response.json()["data"]
            if len(data) != len(batch):
                raise RuntimeError(
                    f"Perplexity returned {len(data)} embeddings for {len(batch)} inputs."
                )

            for item in sorted(data, key=lambda result: result["index"]):
                vector = np.frombuffer(
                    base64.b64decode(item["embedding"]), dtype=np.int8
                ).astype(np.float32)
                if vector.size != 1024:
                    raise ValueError(
                        f"Expected 1024-dimensional PPLX vectors; received {vector.size}."
                    )
                vectors.append(vector.tolist())
        return vectors

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts)

    @traceable(name="Perplexity query embedding", run_type="embedding", **TIMING_ONLY)
    def embed_query(self, text: str) -> list[float]:
        return self._embed([text])[0]


class TracedQdrantClient(QdrantClient):
    @traceable(name="Qdrant vector search", run_type="retriever", **TIMING_ONLY)
    def query_points(self, *args, **kwargs):
        return super().query_points(*args, **kwargs)


pplx_api_key = os.getenv("PERPLEXITY_API_KEY") or os.getenv("PREPLEXITY_API_KEY")
if not pplx_api_key:
    raise RuntimeError("Set PERPLEXITY_API_KEY in the environment or .env file.")

_embedding_http_client = httpx.Client(
    timeout=120.0,
    follow_redirects=True,
    limits=httpx.Limits(max_connections=100, max_keepalive_connections=20, keepalive_expiry=60.0),
)
atexit.register(_embedding_http_client.close)
embeddings = PerplexityEmbeddings(api_key=pplx_api_key)
qdrant_url = os.getenv("QDRANT_URL")
qdrant_api_key = os.getenv("QDRANT_API_KEY")
collection_name = "cartnest_knowledge_base"

loaded_vector_store = QdrantVectorStore(
    client=TracedQdrantClient(url=qdrant_url, api_key=qdrant_api_key, prefer_grpc=True),
    embedding=embeddings,
    collection_name=collection_name,
)

# query = "What is the return policy for products purchased from CartNest?"
# results = loaded_vector_store.similarity_search(query, k=3)

# for result in results:
#     print("Content: --> ", result.page_content)
#     print("Metadata: --> ", result.metadata)
#     print("----------------------")
