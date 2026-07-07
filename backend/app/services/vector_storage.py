"""
RAG Vector and Relational Storage Manager

Manages the Chroma DB collection for semantic child chunk vectors and
the SQLite database for parent document metadata and full section texts.

Revision 2:
- section_title added to FTS5 virtual table for better keyword coverage
- Improved query_fts_sparse() with smarter stopword filtering and
  multi-column weighted search
- Added clear_all() for clean re-ingestion
"""

import re
import sqlite3
from pathlib import Path
from typing import List, Dict, Optional
import chromadb

# Paths
DB_PATH = Path(__file__).resolve().parent.parent.parent / "rag_storage.db"
CHROMA_PATH = Path(__file__).resolve().parent.parent.parent / "chroma_db"

# ---------------------------------------------------------------------------
# Stopwords to exclude from FTS5 queries
# Words shorter than 4 chars that carry no legal meaning. Legal acronyms
# like RTE, UGC, NMC are kept intentionally.
# ---------------------------------------------------------------------------
_FTS_STOPWORDS = {
    "the", "and", "for", "are", "was", "has", "had", "not", "but", "can",
    "may", "its", "who", "all", "any", "act", "law", "his", "her", "she",
    "him", "they", "them", "their", "from", "with", "this", "that", "will",
    "been", "have", "more", "also", "such", "than", "into", "upon", "does",
    "did", "shall", "been", "each", "both",
}


class RAGStorageManager:
    """Manages Chroma Vector DB and SQLite Document Store."""

    def __init__(self):
        # Initialize SQLite database
        self.conn = sqlite3.connect(str(DB_PATH))
        self.conn.row_factory = sqlite3.Row
        self._init_sqlite_db()

        # Initialize Chroma DB
        self.chroma_client = chromadb.PersistentClient(path=str(CHROMA_PATH))
        self.collection = self.chroma_client.get_or_create_collection(
            name="education_laws",
            metadata={"hnsw:space": "cosine"}  # Using Cosine similarity
        )

    def _init_sqlite_db(self):
        """Create the parent nodes table and FTS5 virtual table in SQLite.

        If the FTS table exists but lacks 'section_title' (old schema),
        it is dropped and recreated with the new schema.
        """
        cursor = self.conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS rag_parent_nodes (
                id TEXT PRIMARY KEY,
                act TEXT NOT NULL,
                chapter TEXT NOT NULL,
                chapter_title TEXT NOT NULL,
                section TEXT NOT NULL,
                section_title TEXT NOT NULL,
                page INTEGER NOT NULL,
                text TEXT NOT NULL
            )
        """)

        # Detect if the FTS table already exists with the old schema (missing section_title).
        # FTS5 virtual tables show up in sqlite_master as type='table'.
        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='rag_parent_nodes_fts'"
        )
        fts_exists = cursor.fetchone() is not None

        if fts_exists:
            # Check for section_title column by doing a harmless probe query
            try:
                cursor.execute(
                    "SELECT section_title FROM rag_parent_nodes_fts LIMIT 1"
                )
            except Exception:
                # Old schema — drop and recreate
                cursor.execute("DROP TABLE IF EXISTS rag_parent_nodes_fts")
                fts_exists = False

        if not fts_exists:
            cursor.execute("""
                CREATE VIRTUAL TABLE rag_parent_nodes_fts USING fts5(
                    id UNINDEXED,
                    act,
                    chapter,
                    section,
                    section_title,
                    text,
                    tokenize='porter unicode61'
                )
            """)

        self.conn.commit()

    def clear_all(self) -> None:
        """
        Wipe all data from SQLite and Chroma DB for a clean re-ingestion.
        """
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM rag_parent_nodes")
        cursor.execute("DELETE FROM rag_parent_nodes_fts")
        self.conn.commit()

        # Delete and recreate the Chroma collection
        try:
            self.chroma_client.delete_collection("education_laws")
        except Exception:
            pass
        self.collection = self.chroma_client.get_or_create_collection(
            name="education_laws",
            metadata={"hnsw:space": "cosine"}
        )

    def save_parent_section(self, parent_id: str, data: Dict) -> None:
        """Upsert a parent section document into the SQLite database and sync with FTS5 index."""
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO rag_parent_nodes
            (id, act, chapter, chapter_title, section, section_title, page, text)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            parent_id,
            data["act"],
            data["chapter"],
            data["chapter_title"],
            data["section"],
            data["section_title"],
            data["page"],
            data["text"]
        ))

        # Sync with FTS5 virtual table (now includes section_title)
        cursor.execute("""
            INSERT OR REPLACE INTO rag_parent_nodes_fts
            (id, act, chapter, section, section_title, text)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            parent_id,
            data["act"],
            data["chapter"],
            data["section"],
            data["section_title"],
            data["text"]
        ))
        self.conn.commit()

    def get_parent_section(self, parent_id: str) -> Optional[Dict]:
        """Retrieve a parent section document from the SQLite database."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM rag_parent_nodes WHERE id = ?", (parent_id,))
        row = cursor.fetchone()
        if row:
            return dict(row)
        return None

    def query_fts_sparse(self, query_text: str, top_k: int = 10) -> List[Dict]:
        """
        Query SQLite FTS5 for matching parent sections using BM25 rank.

        Improvements over v1:
        - Strips stopwords and very short tokens
        - Searches across text AND section_title columns
        - Uses porter stemmer tokenizer (declared at table creation)
        - Falls back gracefully on FTS syntax errors
        """
        # Clean and tokenize
        clean_query = re.sub(r"[^a-zA-Z0-9\s]", " ", query_text)
        words = clean_query.lower().split()

        # Filter stopwords and very short tokens, keep legal acronyms (all-caps ≤ 4 chars)
        filtered = []
        for w in words:
            if len(w) <= 3 and not w.upper() in {"RTE", "UGC", "NMC", "NTA", "IIT", "IIM"}:
                continue
            if w in _FTS_STOPWORDS:
                continue
            filtered.append(w)

        if not filtered:
            return []

        # Build FTS5 query: search text and section_title columns
        # Use OR so partial matches still surface; cross-encoder will rerank
        fts_terms = " OR ".join(filtered)
        fts_query = f"({fts_terms})"

        cursor = self.conn.cursor()
        try:
            cursor.execute("""
                SELECT id, act, chapter, section, section_title, text, rank
                FROM rag_parent_nodes_fts
                WHERE rag_parent_nodes_fts MATCH ?
                ORDER BY rank
                LIMIT ?
            """, (fts_query, top_k))

            results = []
            for row in cursor.fetchall():
                results.append(dict(row))
            return results
        except sqlite3.OperationalError:
            # Fallback: try simpler single-term query with just the first few words
            try:
                simple_query = filtered[0] if filtered else ""
                if not simple_query:
                    return []
                cursor.execute("""
                    SELECT id, act, chapter, section, section_title, text, rank
                    FROM rag_parent_nodes_fts
                    WHERE rag_parent_nodes_fts MATCH ?
                    ORDER BY rank
                    LIMIT ?
                """, (simple_query, top_k))
                return [dict(row) for row in cursor.fetchall()]
            except sqlite3.OperationalError:
                return []

    def save_child_chunk(
        self,
        chunk_id: str,
        text: str,
        embedding: List[float],
        metadata: Dict
    ) -> None:
        """Upsert a child chunk embedding and metadata into Chroma DB."""
        self.collection.upsert(
            ids=[chunk_id],
            embeddings=[embedding],
            metadatas=[metadata],
            documents=[text]
        )

    def query_similar_chunks(
        self,
        query_embedding: List[float],
        top_k: int = 5
    ) -> List[Dict]:
        """
        Query Chroma DB for the top_k most similar child chunks.
        Returns a list of dictionaries containing chunk details and parent IDs.
        """
        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k
        )

        chunks = []
        if results and results["ids"] and len(results["ids"][0]) > 0:
            for idx in range(len(results["ids"][0])):
                chunks.append({
                    "id": results["ids"][0][idx],
                    "text": results["documents"][0][idx],
                    "distance": results["distances"][0][idx] if results["distances"] else None,
                    "metadata": results["metadatas"][0][idx]
                })
        return chunks

    def close(self):
        """Close SQLite connection."""
        self.conn.close()
