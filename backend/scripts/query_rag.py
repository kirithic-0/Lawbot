"""
Advanced RAG Query & Tracing Engine

Implements a 3-stage retrieval pipeline:
1. Act Metadata Pre-filtering
2. Hybrid Search (Chroma DB dense vector + SQLite FTS5 sparse keyword search) with RRF
3. Local Cross-Encoder Reranking (ms-marco-MiniLM-L-6-v2)
"""

import sys
import re
from pathlib import Path
from typing import List, Dict, Optional

# Setup path so it can import from backend app
sys.path.append(str(Path(__file__).resolve().parent.parent))

from app.services.vector_storage import RAGStorageManager
from sentence_transformers import SentenceTransformer, CrossEncoder

# Mapping keywords to canonical Act titles for metadata filtering
ACT_KEYWORDS = {
    r'\b(rte|right\s+to\s+education|children\s+free)\b': "THE RIGHT OF CHILDREN TO FREE AND COMPULSORY EDUCATION ACT, 2009",
    r'\b(ugc|university\s+grants|commission\s+act)\b': "THE UNIVERSITY GRANTS COMMISSION ACT, 1956",
    r'\b(aict|technical\s+education\s+council)\b': "THE ALL INDIA COUNCIL FOR TECHNICAL EDUCATION ACT, 1987",
    r'\b(ncte|teacher\s+education\s+council)\b': "THE NATIONAL COUNCIL FOR TEACHER EDUCATION ACT, 1993",
    r'\b(nmc|medical\s+commission)\b': "THE NATIONAL MEDICAL COMMISSION ACT, 2019",
    r'\b(rights\s+of\s+persons|disabilit)\b': "THE RIGHTS OF PERSONS WITH DISABILITIES ACT, 2016",
    r'\b(pocso|sexual\s+offence|sexual\s+abuse)\b': "THE PROTECTION OF CHILDREN FROM SEXUAL OFFENCES ACT, 2012",
    r'\b(juvenile|care\s+and\s+protection)\b': "THE JUVENILE JUSTICE (CARE AND PROTECTION OF CHILDREN) ACT, 2015",
    r'\b(reservation\s+in\s+admission|admission\s+reservation)\b': "(RESERVATION IN ADMISSION) ACT, 2006",
    r'\b(reservation\s+in\s+teachers|teachers\s+cadre)\b': "CADRE) ACT, 2019",
    r'\b(advocates|bar\s+council|lawyer)\b': "THE ADVOCATES ACT, 1961",
    r'\b(chartered\s+accountants|ica)\b': "THE CHARTERED ACCOUNTANTS ACT, 1949",
    r'\b(cost\s+accountants|cost\s+and\s+works)\b': "THE COST ACCOUNTANTS ACT, 1959",
    r'\b(company\s+secretaries|ics)\b': "THE COMPANY SECRETARIES ACT, 1980",
    r'\b(it\s+act|information\s+technology|cyber\s+law)\b': "THE INFORMATION TECHNOLOGY ACT, 2000",
    r'\b(dpdp|data\s+protection|privacy\s+act)\b': "The Digital Personal Data Protection Act, 2023"
}


def extract_act_filter(query: str) -> Optional[str]:
    """Parse query to check if a specific Act should be pre-filtered."""
    for pattern, canonical_title in ACT_KEYWORDS.items():
        if re.search(pattern, query, re.IGNORECASE):
            return canonical_title
    return None


def run_hybrid_query(query_text: str, top_k: int = 3):
    print(f"\n=============================================================")
    print(f"USER QUERY: '{query_text}'")
    print(f"=============================================================\n")
    
    # --- STAGE 1: METADATA FILTER EXTRACTION ---
    act_filter = extract_act_filter(query_text)
    if act_filter:
        print(f"[STAGE 1] Act pre-filter detected: '{act_filter}'")
    else:
        print("[STAGE 1] Searching across all educational domains (no specific Act filter).")

    # Load dense embedding model
    print("Loading BGE-small embedding model...")
    embed_model = SentenceTransformer("BAAI/bge-small-en-v1.5")
    
    # Generate query embedding
    query_embedding = embed_model.encode(query_text, normalize_embeddings=True).tolist()
    
    # Initialize storage manager
    storage_manager = RAGStorageManager()
    
    # --- STAGE 2: HYBRID RETRIEVAL (DENSE + SPARSE) ---
    print("\n[STAGE 2] Running Dense and Sparse retrieval in parallel...")
    
    # A. Dense Semantic Vector Search (Chroma DB)
    # If act_filter is present, pass it in metadata filters
    if act_filter:
        # Chroma filter syntax
        results = storage_manager.collection.query(
            query_embeddings=[query_embedding],
            n_results=25,
            where={"act": act_filter}
        )
        dense_chunks = []
        if results and results["ids"] and len(results["ids"][0]) > 0:
            for idx in range(len(results["ids"][0])):
                dense_chunks.append({
                    "id": results["ids"][0][idx],
                    "text": results["documents"][0][idx],
                    "metadata": results["metadatas"][0][idx]
                })
    else:
        dense_chunks = storage_manager.query_similar_chunks(query_embedding, top_k=25)
        
    print(f"  - Dense Vector search returned {len(dense_chunks)} child chunk candidates.")
    
    # B. Sparse Keyword Search (SQLite FTS5 BM25)
    sparse_parents = storage_manager.query_fts_sparse(query_text, top_k=25)
    if act_filter:
        # Filter sparse results by Act keyword matching
        sparse_parents = [p for p in sparse_parents if act_filter.lower() in p["act"].lower()]
    print(f"  - Sparse FTS5 search returned {len(sparse_parents)} parent section candidates.")
    
    # C. Reciprocal Rank Fusion (RRF) at Parent Section level
    print("  - Running Reciprocal Rank Fusion (RRF) to merge candidate lists...")
    rrf_scores = {}  # parent_id -> score
    parent_metadata = {}
    
    # smoothing constant
    k = 60
    
    # Score Dense Chunks (mapping child -> parent)
    for rank, chunk in enumerate(dense_chunks, 1):
        parent_id = chunk["metadata"]["parent_id"]
        if parent_id not in rrf_scores:
            rrf_scores[parent_id] = 0.0
            parent_metadata[parent_id] = chunk["metadata"]
        rrf_scores[parent_id] += 1.0 / (k + rank)
        
    # Score Sparse Parents
    for rank, parent in enumerate(sparse_parents, 1):
        parent_id = parent["id"]
        if parent_id not in rrf_scores:
            rrf_scores[parent_id] = 0.0
            parent_metadata[parent_id] = {
                "act": parent["act"],
                "chapter": parent["chapter"],
                "section": parent["section"],
                "page": 1,  # fallback if page is not in FTS5
                "parent_id": parent_id
            }
        rrf_scores[parent_id] += 1.0 / (k + rank)
        
    # Sort by RRF score and take top 15 parents
    sorted_parent_ids = sorted(rrf_scores.keys(), key=lambda x: rrf_scores[x], reverse=True)[:15]
    print(f"  - Reciprocal Rank Fusion merged them into {len(sorted_parent_ids)} unique parent sections.")
    
    # Fetch full parent details from SQLite
    candidate_parents = []
    for pid in sorted_parent_ids:
        parent_doc = storage_manager.get_parent_section(pid)
        if parent_doc:
            candidate_parents.append(parent_doc)
            
    if not candidate_parents:
        print("No matching candidate parent sections found.")
        storage_manager.close()
        return

    # --- STAGE 3: CROSS-ENCODER RERANKING ---
    print("\n[STAGE 3] Loading Cross-Encoder reranker model (ms-marco-MiniLM-L-6-v2)...")
    reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
    
    # Create pairs for scoring: (query, document_text)
    # We will score the full Parent Section text (which guarantees full context evaluation)
    pairs = [(query_text, f"{p['section_title']} {p['text']}") for p in candidate_parents]
    
    print("  - Scoring merged parent sections with Cross-Encoder...")
    rerank_scores = reranker.predict(pairs)
    
    # Attach scores and sort
    for idx, score in enumerate(rerank_scores):
        candidate_parents[idx]["rerank_score"] = float(score)
        
    # Sort by rerank score descending
    reranked_parents = sorted(candidate_parents, key=lambda x: x["rerank_score"], reverse=True)
    
    # --- OUTPUT HIGHEST RELEVANCE CITATION RESULTS ---
    print(f"\n=============================================================")
    print(f"RETRIEVAL RESULT (TOP {top_k} RERANKED)")
    print(f"=============================================================\n")
    
    for idx, parent in enumerate(reranked_parents[:top_k], 1):
        # Format precise citation
        # UGC Act, 1956, Section 12, Chapter III, Page 41
        meta = parent_metadata.get(parent["id"], {})
        
        # Format citation label nicely
        citation_label = f"{parent['act']}, Section {parent['section']}, {parent['chapter']} ({parent['chapter_title']}), Page {parent['page']}"
        
        print(f"[{idx}] RERANK SCORE: {parent['rerank_score']:.4f}")
        print(f"Citation: \033[1;32m{citation_label}\033[0m")
        print(f"Title: {parent['section_title']}")
        print(f"Content:")
        
        # Word wrap text for readability
        text = parent['text']
        wrapped_lines = [text[i:i+95] for i in range(0, len(text), 95)]
        for line in wrapped_lines:
            print(f"  {line}")
        print("-" * 60)
        
    storage_manager.close()


def main():
    # Force output encoding to UTF-8
    sys.stdout.reconfigure(encoding='utf-8')
    
    # Test query
    query = "responsibility of private schools under Section 12 of RTE"
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
        
    run_hybrid_query(query)


if __name__ == "__main__":
    main()
