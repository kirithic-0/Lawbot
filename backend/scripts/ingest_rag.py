"""
RAG Ingestion Script

Parses all PDF Acts in the 'education_laws' directory, performs hierarchical chunking,
generates dense vector embeddings using BAAI/bge-small-en-v1.5, and stores them in
Chroma DB and SQLite.

Revision 2:
- --clear flag wipes existing data before re-ingesting (avoids stale data)
- Smaller chunk size (80 words, 20 overlap) for tighter, more precise embeddings
- Skips sections with fewer than 20 words of real content (footnote artifacts)
- Includes section_title in FTS5 via updated save_parent_section()
"""

import sys
import os
import re
from pathlib import Path
from datetime import datetime
from typing import List

# Setup path so it can import from backend app
sys.path.append(str(Path(__file__).resolve().parent.parent))

from app.services.pdf_parser import LegalPDFParser
from app.services.vector_storage import RAGStorageManager
from sentence_transformers import SentenceTransformer
from tqdm import tqdm

# Paths
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
LAWS_DIR = WORKSPACE_ROOT / "education_laws"

# Minimum word count for a section to be ingested
MIN_SECTION_WORDS = 20

# Chunk parameters — smaller chunks improve embedding precision
CHUNK_SIZE = 80    # words per chunk (was 120)
CHUNK_OVERLAP = 20  # overlap words (was 30)


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> List[str]:
    """Split text into chunks of chunk_size words with overlap."""
    words = text.split()
    if len(words) <= chunk_size:
        return [text]

    chunks = []
    start = 0
    while start < len(words):
        end = start + chunk_size
        chunk_words = words[start:end]
        chunks.append(" ".join(chunk_words))
        step = max(1, chunk_size - overlap)
        start += step
    return chunks


def main():
    # Force output encoding to UTF-8
    sys.stdout.reconfigure(encoding='utf-8')

    # Parse --clear flag
    do_clear = "--clear" in sys.argv
    if do_clear:
        print("[--clear] Wiping existing RAG database and Chroma collection...")

    print("Initializing RAG Ingestion Pipeline...")
    print(f"  Chunk size: {CHUNK_SIZE} words | Overlap: {CHUNK_OVERLAP} words")
    print(f"  Min section words: {MIN_SECTION_WORDS}")

    # 1. Load Embedding Model
    print("\nLoading SentenceTransformer model (BAAI/bge-small-en-v1.5)...")
    embedding_model = SentenceTransformer("BAAI/bge-small-en-v1.5")

    # 2. Initialize storage manager
    storage_manager = RAGStorageManager()

    # 3. Optionally clear existing data
    if do_clear:
        storage_manager.clear_all()
        print("[--clear] Done. Database is clean.\n")

    # 4. Scan for PDF files in the target folder
    pdf_files = list(LAWS_DIR.glob("*.pdf"))
    if not pdf_files:
        print(f"Error: No PDF files found in {LAWS_DIR}")
        return

    print(f"Found {len(pdf_files)} PDF Acts to parse.\n")

    total_sections_ingested = 0
    total_chunks_ingested = 0
    total_sections_skipped = 0

    # Process each PDF Act
    for pdf_path in pdf_files:
        print(f"Parsing: {pdf_path.name}...")
        try:
            parser = LegalPDFParser(pdf_path)
            sections = parser.parse()
            print(f"  Act name : {parser.act_name}")
            print(f"  Extracted: {len(sections)} sections")

            act_slug = re.sub(r'[^a-zA-Z0-9]', '_', parser.act_name)

            sections_this_act = 0
            skipped_this_act = 0

            # Index sections and generate child chunks
            for sec in tqdm(sections, desc=f"  Indexing {pdf_path.name[:30]}"):
                section_num = sec["section"]
                section_text = sec["text"]

                # Skip footnote-only / near-empty sections
                word_count = len(section_text.split())
                if word_count < MIN_SECTION_WORDS:
                    skipped_this_act += 1
                    total_sections_skipped += 1
                    continue

                parent_id = f"{act_slug}_Sec_{section_num}"

                # Save parent section to SQLite (includes section_title now)
                storage_manager.save_parent_section(parent_id, sec)
                total_sections_ingested += 1
                sections_this_act += 1

                # Split section text into child chunks
                chunks = chunk_text(section_text)

                # Generate embeddings and save child chunks to Chroma DB
                for idx, chunk_text_content in enumerate(chunks):
                    chunk_id = f"{parent_id}_Chunk_{idx}"

                    # Generate embedding
                    embedding = embedding_model.encode(
                        chunk_text_content, normalize_embeddings=True
                    ).tolist()

                    # Build metadata structure
                    metadata = {
                        "act": parser.act_name,
                        "chapter": sec["chapter"],
                        "section": section_num,
                        "section_title": sec["section_title"],
                        "page": int(sec["page"]),
                        "domain": "education",
                        "parent_id": parent_id
                    }

                    # Save child to Chroma DB
                    storage_manager.save_child_chunk(
                        chunk_id, chunk_text_content, embedding, metadata
                    )
                    total_chunks_ingested += 1

            print(f"  Ingested: {sections_this_act} sections | Skipped: {skipped_this_act} (too short)")

        except Exception as e:
            print(f"  [ERROR] Failed to process {pdf_path.name}: {e}")
            import traceback
            traceback.print_exc()
            continue

    storage_manager.close()

    print("\n" + "=" * 55)
    print("INGESTION COMPLETION SUMMARY")
    print("=" * 55)
    print(f"Total Acts Indexed:                 {len(pdf_files)}")
    print(f"Total Sections Ingested (SQLite):   {total_sections_ingested}")
    print(f"Total Sections Skipped (too short): {total_sections_skipped}")
    print(f"Total Child Chunks (Chroma DB):     {total_chunks_ingested}")
    print("=" * 55)


if __name__ == "__main__":
    main()
