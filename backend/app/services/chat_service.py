import asyncio
from typing import List, Dict, Any, Tuple
from groq import AsyncGroq
from app.utils.settings import settings
from app.utils.logging_config import logger
from app.rag.vector_db import VectorDB

CHAT_MODEL = "llama3-8b-8192"   # Free on Groq


class ChatService:
    def __init__(self, vector_db: VectorDB):
        self.vector_db = vector_db
        self._embedder = None
        # Session history: { conversation_id: [ {"role":"user"|"assistant", "content":"..."} ] }
        self.sessions: Dict[str, List[Dict[str, str]]] = {}

    def _get_embedder(self):
        """Lazy-load sentence-transformers model (runs fully locally, no API needed)."""
        if self._embedder is None:
            try:
                from sentence_transformers import SentenceTransformer
                logger.info("Loading local embedding model (all-MiniLM-L6-v2)...")
                self._embedder = SentenceTransformer("all-MiniLM-L6-v2")
                logger.info("Local embedding model loaded. Embedding dim: 384")
            except ImportError:
                raise RuntimeError(
                    "sentence-transformers is not installed. "
                    "Run: pip install sentence-transformers"
                )
        return self._embedder

    def _get_groq_client(self) -> AsyncGroq:
        key = settings.groq_api_key
        if not key:
            raise ValueError(
                "GROQ_API_KEY is missing. Get a free key at https://console.groq.com/keys "
                "and add it to your .env file."
            )
        return AsyncGroq(api_key=key)

    async def get_embeddings(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings locally using sentence-transformers (no API needed)."""
        embedder = self._get_embedder()
        # Run in thread pool to avoid blocking the event loop
        embeddings = await asyncio.to_thread(
            lambda: embedder.encode(texts, show_progress_bar=False).tolist()
        )
        return embeddings

    async def get_query_embedding(self, text: str) -> List[float]:
        """Generate a single query embedding."""
        result = await self.get_embeddings([text])
        return result[0]

    async def generate_answer(
        self,
        repo_id: str,
        query: str,
        conversation_id: str
    ) -> Tuple[str, List[Dict[str, Any]]]:
        # 1. Embed the query locally
        query_vector = await self.get_query_embedding(query)

        # 2. Search Qdrant for relevant code chunks
        citations = self.vector_db.search_similar(repo_id, query_vector, top_k=5)

        # 3. Build context
        context_blocks = []
        for c in citations:
            block = (
                f"File: {c['path']} (Lines {c['line_start']}-{c['line_end']})\n"
                f"```\n{c['content']}\n```"
            )
            context_blocks.append(block)
        context_str = "\n\n---\n\n".join(context_blocks) if context_blocks else "No relevant code found."

        system_prompt = (
            "You are 'Codebase Chat AI', an expert AI software engineer. "
            "Answer the developer's question using the retrieved code context below. "
            "Be accurate, concise, and professional. Format your response in Markdown.\n\n"
            f"Retrieved Code Context:\n{context_str}"
        )

        # 4. Load/trim conversation history
        if conversation_id not in self.sessions:
            self.sessions[conversation_id] = []
        history = self.sessions[conversation_id][-10:]

        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(history)
        messages.append({"role": "user", "content": query})

        # 5. Call Groq API (free)
        client = self._get_groq_client()
        response = await client.chat.completions.create(
            model=CHAT_MODEL,
            messages=messages,
            temperature=0.2,
            max_tokens=2048
        )
        answer = response.choices[0].message.content

        # 6. Save history
        self.sessions[conversation_id] = history + [
            {"role": "user", "content": query},
            {"role": "assistant", "content": answer}
        ]

        # 7. Format citations
        formatted_citations = [
            {
                "filename": c["filename"],
                "path": c["path"],
                "line_start": c["line_start"],
                "line_end": c["line_end"],
                "code_snippet": c["content"]
            }
            for c in citations
        ]

        return answer, formatted_citations
