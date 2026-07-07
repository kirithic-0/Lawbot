"""
NyayaBot Advanced RAG Service

Encapsulates the 2-stage retrieval pipeline:
1. Hybrid Search (Chroma dense + SQLite FTS5 sparse) with weighted RRF
2. Cross-Encoder Reranking

Revision 2:
- Dense results get 2x RRF weight vs sparse (dense is more precise)
- Rerank threshold raised from -5.0 to 0.0 to cut irrelevant noise
- Cross-encoder input uses section_title more prominently
- Dense pool increased to 40 chunks for better recall
"""

from typing import List, Dict, Tuple, Optional
from app.services.vector_storage import RAGStorageManager
from sentence_transformers import SentenceTransformer, CrossEncoder
from app.core.config import settings

# Cache models at module level for fast inference
_embed_model = None
_reranker = None


def get_embed_model() -> SentenceTransformer:
    global _embed_model
    if _embed_model is None:
        device = getattr(settings, "RAG_DEVICE", "cpu")
        _embed_model = SentenceTransformer("BAAI/bge-small-en-v1.5", device=device)
    return _embed_model


def get_reranker() -> CrossEncoder:
    global _reranker
    if _reranker is None:
        device = getattr(settings, "RAG_DEVICE", "cpu")
        _reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", device=device)
    return _reranker


class LegalRAGService:
    """Service to handle document retrieval and context construction."""

    @staticmethod
    def retrieve_context_and_citations(
        query_text: str,
        embed_model: Optional[SentenceTransformer] = None,
        reranker: Optional[CrossEncoder] = None,
        top_k: int = 15,
        threshold: float = -4.0
    ) -> Tuple[str, List[Dict]]:
        """
        Executes hybrid retrieval, fuses results using weighted RRF,
        reranks with cross-encoder, applies threshold filtering, and returns:
        1. Context text block for the LLM prompt.
        2. Citation list with metadata for frontend rendering.

        RRF weighting:
        - Dense (semantic) results: k = 60  (lower k → higher weight)
        - Sparse (FTS keyword) results: k = 120 (higher k → lower weight)
        This reflects that dense retrieval is generally more precise for
        legal queries, while sparse is good for catching exact term matches.
        """
        # Inject preloaded models if available, fallback to local cache
        if embed_model is None:
            embed_model = get_embed_model()
        if reranker is None:
            reranker = get_reranker()

        query_embedding = embed_model.encode(query_text, normalize_embeddings=True).tolist()

        storage_manager = RAGStorageManager()

        # 1. Dense Semantic Query — larger pool for better recall
        dense_chunks = storage_manager.query_similar_chunks(query_embedding, top_k=40)

        # 2. Sparse FTS5 BM25 Query
        sparse_parents = storage_manager.query_fts_sparse(query_text, top_k=25)

        # 3. Weighted Reciprocal Rank Fusion (RRF)
        # Dense uses k=60, sparse uses k=120 → dense gets ~2x weight
        K_DENSE = 60
        K_SPARSE = 120

        rrf_scores: Dict[str, float] = {}
        parent_metadata: Dict[str, Dict] = {}

        for rank, chunk in enumerate(dense_chunks, 1):
            parent_id = chunk["metadata"]["parent_id"]
            if parent_id not in rrf_scores:
                rrf_scores[parent_id] = 0.0
                parent_metadata[parent_id] = chunk["metadata"]
            rrf_scores[parent_id] += 1.0 / (K_DENSE + rank)

        for rank, parent in enumerate(sparse_parents, 1):
            parent_id = parent["id"]
            if parent_id not in rrf_scores:
                rrf_scores[parent_id] = 0.0
                parent_metadata[parent_id] = {
                    "act": parent["act"],
                    "chapter": parent["chapter"],
                    "section": parent["section"],
                    "section_title": parent.get("section_title", ""),
                    "page": 1,
                    "parent_id": parent_id
                }
            rrf_scores[parent_id] += 1.0 / (K_SPARSE + rank)

        # Take top 20 candidates into the reranker (more than before for safety)
        sorted_parent_ids = sorted(
            rrf_scores.keys(), key=lambda x: rrf_scores[x], reverse=True
        )[:20]

        # Fetch full parent details from SQLite
        candidate_parents = []
        for pid in sorted_parent_ids:
            parent_doc = storage_manager.get_parent_section(pid)
            if parent_doc:
                candidate_parents.append(parent_doc)

        if not candidate_parents:
            storage_manager.close()
            return "", []

        # 4. Cross-Encoder Reranking
        # Include section_title prominently in the passage so the reranker
        # understands what the section is about, not just its raw text
        pairs = [
            (query_text, f"{p['section_title']}. {p['text']}")
            for p in candidate_parents
        ]
        rerank_scores = reranker.predict(pairs)

        for idx, score in enumerate(rerank_scores):
            candidate_parents[idx]["rerank_score"] = float(score)

        # Filter by threshold — only keep sections the reranker thinks are relevant
        filtered_parents = [
            p for p in candidate_parents if p.get("rerank_score", -99.0) >= threshold
        ]

        # Sort and take at most top_k
        reranked_parents = sorted(
            filtered_parents, key=lambda x: x["rerank_score"], reverse=True
        )[:top_k]

        storage_manager.close()

        # 5. Build context string and citation details
        context_parts = []
        citations = []

        for idx, parent in enumerate(reranked_parents, 1):
            meta = parent_metadata.get(parent["id"], {})
            page_num = parent.get("page", meta.get("page", 1))

            # Citation for LLM prompt context
            context_parts.append(
                f"Source [{idx}]: {parent['act']}, Section {parent['section']}, "
                f"{parent['chapter']} ({parent['chapter_title']}), Page {page_num}\n"
                f"Section Title: {parent['section_title']}\n"
                f"Content: {parent['text']}\n"
            )

            # Citation metadata for frontend
            citations.append({
                "act": parent["act"],
                "section": parent["section"],
                "chapter": parent["chapter"],
                "chapter_title": parent["chapter_title"],
                "page": page_num,
                "section_title": parent["section_title"],
                "text": parent["text"],
                "rerank_score": parent.get("rerank_score")
            })

        context_text = "\n\n".join(context_parts)
        return context_text, citations
