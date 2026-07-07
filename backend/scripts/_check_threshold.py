"""Score RTE Section 16 against the expel query to calibrate threshold."""
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.append('.')

from sentence_transformers import CrossEncoder, SentenceTransformer
from app.services.vector_storage import RAGStorageManager

embed_model = SentenceTransformer("BAAI/bge-small-en-v1.5")
reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")

query = "Can a school expel a student?"

storage = RAGStorageManager()
sec16 = storage.get_parent_section("THE_RIGHT_OF_CHILDREN_TO_FREE_AND_COMPULSORY_EDUCATION_ACT__2009_Sec_16")
storage.close()

if sec16:
    score = reranker.predict([(query, f"{sec16['section_title']}. {sec16['text']}")])
    print(f"Section 16 title: {sec16['section_title']}")
    print(f"Rerank score for 'Can a school expel a student?': {score[0]:.4f}")
    print(f"Text preview: {sec16['text'][:300]}")
else:
    print("Section 16 not found by that ID")

# Also run dense retrieval to see where sec 16 lands
qe = embed_model.encode(query, normalize_embeddings=True).tolist()
storage2 = RAGStorageManager()
dense = storage2.query_similar_chunks(qe, top_k=40)
sparse = storage2.query_fts_sparse(query, top_k=25)
storage2.close()

print("\n-- Dense results (top 10):")
for i, c in enumerate(dense[:10], 1):
    pid = c['metadata']['parent_id']
    is_sec16 = 'Sec_16' in pid and 'FREE' in pid
    mark = "<<< SEC 16 RTE" if is_sec16 else ""
    print(f"  {i}. {c['metadata'].get('act','')[:45]} | Sec {c['metadata'].get('section','')} | dist={c['distance']:.4f} {mark}")

print("\n-- Sparse FTS results (top 10):")
for i, p in enumerate(sparse[:10], 1):
    is_sec16 = 'Sec_16' in p.get('id','') and 'FREE' in p.get('id','')
    mark = "<<< SEC 16 RTE" if is_sec16 else ""
    print(f"  {i}. {p.get('act','')[:45]} | Sec {p.get('section','')} {mark}")
