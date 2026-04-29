"""
HIK — ChromaDB vector memory for long-term conversation storage.
Stores and recalls past conversations using semantic similarity.
"""

import threading
from typing import Optional, List, Dict, Any

from utils.logger import get_logger
from utils.helpers import get_config, get_project_root, ensure_dir

logger = get_logger(__name__)


class VectorMemory:
    """
    Long-term conversation memory using ChromaDB.

    Stores user interactions as vector embeddings for semantic recall.
    Useful for "remember when I asked about..." type queries.

    Features:
    - ChromaDB persistent storage
    - all-MiniLM-L6-v2 embeddings (lightweight)
    - Semantic search by similarity
    - Thread-safe operations
    - Lazy loading (loads DB on first use)
    """

    def __init__(self):
        self._db_dir = str(
            get_project_root() / get_config("memory.chromadb_dir", "chroma_data")
        )
        self._collection_name = "conversations"
        self._client = None
        self._collection = None
        self._is_loaded = False
        self._lock = threading.Lock()
        self._doc_counter = 0

        logger.info(f"VectorMemory initialized — dir={self._db_dir}")

    @property
    def is_loaded(self) -> bool:
        """Whether the vector store is loaded."""
        return self._is_loaded

    def load(self) -> bool:
        """
        Load ChromaDB and create/open the collection.

        Includes automatic corruption recovery — if the database is
        locked or corrupted, it wipes the directory and starts fresh.

        Returns:
            True if loaded successfully.
        """
        with self._lock:
            if self._is_loaded:
                return True

            try:
                return self._try_load()
            except ImportError:
                logger.warning(
                    "chromadb not installed — memory disabled. "
                    "pip install chromadb"
                )
                return False
            except Exception as e:
                # Corruption recovery: wipe and retry once
                logger.warning(f"VectorMemory corrupted ({e}), recovering...")
                return self._recover_and_retry()

    def _try_load(self) -> bool:
        """Attempt to load ChromaDB. Raises on failure."""
        import chromadb

        ensure_dir(self._db_dir)

        self._client = chromadb.PersistentClient(path=self._db_dir)
        self._collection = self._client.get_or_create_collection(
            name=self._collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        self._doc_counter = self._collection.count()
        self._is_loaded = True
        logger.info(
            f"VectorMemory loaded — {self._doc_counter} existing memories"
        )
        return True

    def _recover_and_retry(self) -> bool:
        """Wipe corrupted DB directory and retry loading."""
        import shutil
        from pathlib import Path

        db_path = Path(self._db_dir)
        backup_path = db_path.with_name(db_path.name + "_corrupted")

        try:
            # Move corrupted DB to backup instead of deleting
            if db_path.exists():
                if backup_path.exists():
                    shutil.rmtree(backup_path)
                db_path.rename(backup_path)
                logger.info(f"Corrupted DB backed up to {backup_path}")

            # Retry fresh
            return self._try_load()
        except Exception as e2:
            logger.error(f"VectorMemory recovery failed: {e2}")
            return False

    def store(self, text: str, metadata: Optional[Dict[str, Any]] = None) -> bool:
        """
        Store a conversation turn in vector memory.

        Args:
            text: Text to store (user query + assistant response).
            metadata: Optional metadata (timestamp, intent, etc.).

        Returns:
            True if stored successfully.
        """
        if not self._is_loaded:
            if not self.load():
                return False

        if not text or not text.strip():
            return False

        try:
            self._doc_counter += 1
            doc_id = f"turn_{self._doc_counter}"

            meta = metadata or {}
            # ChromaDB only accepts str, int, float, bool in metadata
            safe_meta = {}
            for k, v in meta.items():
                if isinstance(v, (str, int, float, bool)):
                    safe_meta[k] = v
                else:
                    safe_meta[k] = str(v)

            self._collection.add(
                documents=[text.strip()],
                ids=[doc_id],
                metadatas=[safe_meta] if safe_meta else None,
            )

            logger.debug(f"Memory stored: {doc_id} — '{text[:50]}...'")
            return True

        except Exception as e:
            logger.error(f"Memory store failed: {e}")
            return False

    def recall(self, query: str, n_results: int = 3) -> List[Dict[str, Any]]:
        """
        Recall relevant past conversations by semantic similarity.

        Args:
            query: Search query text.
            n_results: Maximum number of results.

        Returns:
            List of dicts with 'text', 'metadata', and 'distance'.
        """
        if not self._is_loaded:
            if not self.load():
                return []

        if not query or not query.strip():
            return []

        try:
            results = self._collection.query(
                query_texts=[query.strip()],
                n_results=min(n_results, self._doc_counter or 1),
            )

            memories = []
            if results and results.get("documents"):
                docs = results["documents"][0]
                metas = results.get("metadatas", [[]])[0]
                dists = results.get("distances", [[]])[0]

                for i, doc in enumerate(docs):
                    memories.append({
                        "text": doc,
                        "metadata": metas[i] if i < len(metas) else {},
                        "distance": dists[i] if i < len(dists) else 0.0,
                    })

            logger.debug(f"Memory recall: '{query[:30]}...' → {len(memories)} results")
            return memories

        except Exception as e:
            logger.error(f"Memory recall failed: {e}")
            return []

    def get_count(self) -> int:
        """Get total number of stored memories."""
        if not self._is_loaded:
            return 0
        try:
            return self._collection.count()
        except Exception:
            return self._doc_counter

    def unload(self):
        """Unload the vector store to free memory."""
        with self._lock:
            self._client = None
            self._collection = None
            self._is_loaded = False
            logger.info("VectorMemory unloaded")

    def get_status(self) -> dict:
        """Get memory status."""
        return {
            "is_loaded": self._is_loaded,
            "total_memories": self.get_count(),
            "db_dir": self._db_dir,
        }
