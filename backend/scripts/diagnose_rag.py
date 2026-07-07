"""
RAG Diagnostic Script — Revision 2
Evaluates retrieval quality after the pipeline fixes.
Checks all 5 benchmark queries and prints pass/fail.
"""

import sys
import sqlite3
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from app.services.vector_storage import RAGStorageManager
from sentence_transformers import SentenceTransformer, CrossEncoder

DB_PATH = Path(__file__).resolve().parent.parent / "rag_storage.db"

# ── Benchmark queries and expected results ──────────────────────────────────
# Each entry: (query, expected_act_substring, expected_section)
BENCHMARKS = [
    (
        "responsibility of private schools under Section 12 of RTE",
        "FREE AND COMPULSORY", "12"
    ),
    (
        "Can a school expel a student?",
        "FREE AND COMPULSORY", "16"
    ),
    (
        "qualifications required for appointment as a teacher",
        "FREE AND COMPULSORY", "23"
    ),
    (
        "rights of disabled students in higher education",
        "DISABILITIES", "32"
    ),
    (
        "punishment for sexual offence against child",
        "SEXUAL OFFENCES", "4"
    ),
]


def check_db_state():
    conn = sqlite3.connect(str(DB_PATH))
    c = conn.cursor()
    print("=" * 60)
    print("DATABASE STATE")
    print("=" * 60)
    c.execute("SELECT COUNT(*) FROM rag_parent_nodes")
    print(f"  Parent sections: {c.fetchone()[0]}")
    c.execute("SELECT COUNT(*) FROM rag_parent_nodes_fts")
    print(f"  FTS indexed rows: {c.fetchone()[0]}")

    print("\n  Sections per Act:")
    c.execute("SELECT act, COUNT(*) as cnt FROM rag_parent_nodes GROUP BY act ORDER BY cnt DESC")
    for r in c.fetchall():
        print(f"    {r[1]:4d}  {r[0]}")

    print("\n  Sections with < 20 words (should be 0):")
    c.execute("SELECT COUNT(*) FROM rag_parent_nodes WHERE LENGTH(text) - LENGTH(REPLACE(text,' ','')) < 19")
    print(f"    {c.fetchone()[0]}")

    # Verify fixed act names
    print("\n  Checking previously-broken Act names:")
    c.execute("SELECT DISTINCT act FROM rag_parent_nodes WHERE act LIKE '%RESERVATION%' OR act LIKE '%CADRE%'")
    for r in c.fetchall():
        print(f"    {r[0]}")

    conn.close()


def run_retrieval_test(query_text, embed_model, reranker):
    query_embedding = embed_model.encode(query_text, normalize_embeddings=True).tolist()
    storage = RAGStorageManager()

    # Dense
    dense_chunks = storage.query_similar_chunks(query_embedding, top_k=40)
    # Sparse
    sparse = storage.query_fts_sparse(query_text, top_k=25)

    # Weighted RRF
    K_DENSE, K_SPARSE = 60, 120
    rrf = {}
    meta = {}
    for rank, chunk in enumerate(dense_chunks, 1):
        pid = chunk["metadata"]["parent_id"]
        rrf[pid] = rrf.get(pid, 0.0) + 1.0 / (K_DENSE + rank)
        meta[pid] = chunk["metadata"]
    for rank, p in enumerate(sparse, 1):
        pid = p["id"]
        rrf[pid] = rrf.get(pid, 0.0) + 1.0 / (K_SPARSE + rank)

    sorted_pids = sorted(rrf.keys(), key=lambda x: rrf[x], reverse=True)[:20]
    candidates = [doc for pid in sorted_pids if (doc := storage.get_parent_section(pid))]

    if not candidates:
        storage.close()
        return []

    pairs = [(query_text, f"{p['section_title']}. {p['text']}") for p in candidates]
    scores = reranker.predict(pairs)
    for i, score in enumerate(scores):
        candidates[i]["rerank_score"] = float(score)

    reranked = sorted(
        [p for p in candidates if p["rerank_score"] >= -4.0],
        key=lambda x: x["rerank_score"],
        reverse=True
    )

    storage.close()
    return reranked


def main():
    sys.stdout.reconfigure(encoding='utf-8')

    check_db_state()

    print("\n\nLoading models...")
    embed_model = SentenceTransformer("BAAI/bge-small-en-v1.5")
    reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
    print("Models ready.\n")

    passed = 0
    failed = 0

    for query, exp_act, exp_sec in BENCHMARKS:
        print("=" * 70)
        print(f"QUERY: {query!r}")
        print(f"EXPECTED: Act containing '{exp_act}', Section {exp_sec}")
        print("-" * 70)

        results = run_retrieval_test(query, embed_model, reranker)

        if not results:
            print("  ❌ FAIL — No results above threshold!")
            failed += 1
            continue

        # Print top 5 results
        for i, r in enumerate(results[:5], 1):
            marker = "✅" if (exp_act.upper() in r['act'].upper() and str(r['section']) == exp_sec) else "  "
            print(f"  {marker} [{i}] Score: {r['rerank_score']:.3f} | {r['act'][:55]} | Sec {r['section']}: {r['section_title'][:45]}")

        # Check if expected result is in top-3
        top3 = results[:3]
        found = any(
            exp_act.upper() in r['act'].upper() and str(r['section']) == exp_sec
            for r in top3
        )

        if found:
            print(f"\n  ✅ PASS — Correct result in top 3\n")
            passed += 1
        else:
            print(f"\n  ❌ FAIL — Correct result NOT in top 3\n")
            failed += 1

    print("=" * 70)
    print(f"RESULTS: {passed}/{passed + failed} benchmarks passed")
    print("=" * 70)


if __name__ == "__main__":
    main()
