import uuid
import hashlib
from typing import List, Dict, Any, Optional
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
from app.utils.settings import settings
from app.utils.logging_config import logger


class VectorDB:
    """Vector database wrapper with lazy Qdrant client initialization.
    
    The client is not created at import time — only on first use.
    This prevents the 'already locked' error when uvicorn --reload
    spawns two processes that both attempt to lock the local Qdrant DB.
    """

    def __init__(self):
        self._client: Optional[QdrantClient] = None

    @property
    def client(self) -> QdrantClient:
        """Lazily create and cache the Qdrant client on first access."""
        if self._client is None:
            if settings.qdrant_url:
                logger.info(f"Connecting to remote Qdrant database at {settings.qdrant_url}...")
                self._client = QdrantClient(
                    url=settings.qdrant_url,
                    api_key=settings.qdrant_api_key or None
                )
            else:
                local_path = settings.clean_qdrant_path or "./qdrant_db"
                logger.info(f"Connecting to local file-based Qdrant database at {local_path}...")
                self._client = QdrantClient(path=str(local_path))
        return self._client

    def _get_collection_name(self, repo_id: str) -> str:
        return f"repo_{repo_id}"

    def delete_collection(self, repo_id: str):
        collection_name = self._get_collection_name(repo_id)
        try:
            self.client.delete_collection(collection_name)
        except Exception as e:
            logger.warning(f"Failed to delete collection {collection_name}: {e}")

    def create_collection_if_not_exists(self, repo_id: str, vector_size: int = 1536):
        collection_name = self._get_collection_name(repo_id)
        try:
            collections = self.client.get_collections().collections
            exist_names = [c.name for c in collections]

            if collection_name not in exist_names:
                logger.info(f"Creating Qdrant collection: {collection_name}")
                self.client.create_collection(
                    collection_name=collection_name,
                    vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE)
                )
        except Exception as e:
            logger.error(f"Error creating collection: {e}")
            raise

    def store_chunks(self, repo_id: str, chunks: List[Dict[str, Any]], embeddings: List[List[float]]):
        if not chunks or not embeddings:
            return
        collection_name = self._get_collection_name(repo_id)
        self.create_collection_if_not_exists(repo_id, vector_size=len(embeddings[0]))

        points = []
        for i, chunk in enumerate(chunks):
            embedding = embeddings[i]
            content_hash = hashlib.md5(chunk["content"].encode("utf-8")).hexdigest()
            stable_string = f"{chunk['path']}_{chunk['chunk_type']}_{chunk['line_start']}_{chunk['line_end']}_{content_hash}"
            point_id = str(uuid.uuid5(uuid.NAMESPACE_URL, stable_string))

            payload = {
                "content": chunk["content"],
                "filename": chunk["filename"],
                "path": chunk["path"],
                "language": chunk["language"],
                "chunk_type": chunk["chunk_type"],
                "class_name": chunk.get("class_name"),
                "function_name": chunk.get("function_name"),
                "line_start": chunk["line_start"],
                "line_end": chunk["line_end"]
            }
            points.append(PointStruct(id=point_id, vector=embedding, payload=payload))

        logger.info(f"Upserting {len(points)} points...")
        batch_size = 100
        for i in range(0, len(points), batch_size):
            batch = points[i: i + batch_size]
            self.client.upsert(collection_name=collection_name, points=batch)

    def search_similar(self, repo_id: str, query_vector: List[float], top_k: int = 5) -> List[Dict[str, Any]]:
        collection_name = self._get_collection_name(repo_id)
        try:
            collections = self.client.get_collections().collections
            exist_names = [c.name for c in collections]
            if collection_name not in exist_names:
                return []

            search_results = self.client.search(
                collection_name=collection_name,
                query_vector=query_vector,
                limit=top_k
            )
            return [hit.payload for hit in search_results]
        except Exception as e:
            logger.error(f"Error searching Qdrant: {e}")
            return []
