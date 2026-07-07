"""Quick spot-check: what does the pipeline retrieve for the attendance query?"""
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.append('.')

from sentence_transformers import SentenceTransformer, CrossEncoder
from app.services.vector_storage import RAGStorageManager

embed_model = SentenceTransformer("BAAI/bge-small-en-v1.5")
reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")

query = "Is it necessary that I have to have a 75% attendance in school"

qe = embed_model.encode(query, normalize_embeddings=True).tolist()
storage = RAGStorageManager()

dense = storage.query_similar_chunks(qe, top_k=40)
sparse = storage.query_fts_sparse(query, top_k=25)

K_DENSE, K_SPARSE = 60, 120
rrf = {}
for rank, c in enumerate(dense, 1):
    pid = c["metadata"]["parent_id"]
    rrf[pid] = rrf.get(pid, 0.0) + 1.0 / (K_DENSE + rank)
for rank, p in enumerate(sparse, 1):
    pid = p["id"]
    rrf[pid] = rrf.get(pid, 0.0) + 1.0 / (K_SPARSE + rank)

sorted_pids = sorted(rrf.keys(), key=lambda x: rrf[x], reverse=True)[:20]
candidates = [doc for pid in sorted_pids if (doc := storage.get_parent_section(pid))]
storage.close()

pairs = [(query, f"{p['section_title']}. {p['text']}") for p in candidates]
scores = reranker.predict(pairs)
for i, s in enumerate(scores):
    candidates[i]["rerank_score"] = float(s)

reranked = sorted(candidates, key=lambda x: x["rerank_score"], reverse=True)

print(f"Query: {query!r}\n")
print("Top results (all above -4.0 threshold):")
above = [r for r in reranked if r["rerank_score"] >= -4.0]
if not above:
    print("  NONE — all results below threshold. System correctly returns 'cannot find'.")
else:
    for i, r in enumerate(above[:8], 1):
        print(f"  [{i}] Score: {r['rerank_score']:.3f} | {r['act'][:55]} | Sec {r['section']}: {r['section_title'][:60]}")
        # Check if 75% or attendance mentioned
        has_75 = "75" in r["text"]
        has_attend = "attendance" in r["text"].lower()
        print(f"       Contains '75%': {has_75} | Contains 'attendance': {has_attend}")

print("\nDoes any indexed section mention '75' or 'attendance'?")
import sqlite3
conn = sqlite3.connect("rag_storage.db")
c = conn.cursor()
c.execute("SELECT COUNT(*) FROM rag_parent_nodes WHERE text LIKE '%75%' AND text LIKE '%attendance%'")
print(f"  Sections with '75' AND 'attendance': {c.fetchone()[0]}")
c.execute("SELECT act, section, section_title FROM rag_parent_nodes WHERE text LIKE '%attendance%' LIMIT 10")
rows = c.fetchall()
print(f"  Sections mentioning 'attendance' ({len(rows)} found):")
for r in rows:
    print(f"    {r[0][:50]} | Sec {r[1]}: {r[2][:55]}")
conn.close()
