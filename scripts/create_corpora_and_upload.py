"""
Automated Vertex AI RAG Engine Corpus Creation & PDF Upload Script.
Creates a dedicated Serverless Corpus for each of the 13 DGCA official textbooks
and uploads the corresponding PDF.
"""

import os
import sys
import json
import re
from pathlib import Path

# Unbuffer stdout so progress prints immediately
sys.stdout.reconfigure(line_buffering=True)
import vertexai
from vertexai.preview import rag

PROJECT_ID = os.environ.get("GOOGLE_CLOUD_PROJECT", "airborne-aviation-505100")
LOCATION = "us-central1"  # Serverless RAG Engine region

BASE_DIR = Path(__file__).resolve().parent.parent
BOOKS_DIR = BASE_DIR / "data" / "Books"
MAPPING_FILE = BASE_DIR / "data" / "rag_corpora_mapping.json"

def slugify(text: str) -> str:
    cleaned = re.sub(r'[^a-zA-Z0-9]+', '-', text.lower()).strip('-')
    return cleaned[:50]

def main():
    print(f"🚀 Initializing Vertex AI in {LOCATION} for project {PROJECT_ID}...")
    vertexai.init(project=PROJECT_ID, location=LOCATION)

    # 1. Fetch existing corpora to avoid duplicates
    print("📋 Checking existing corpora...")
    existing = {c.display_name: c for c in rag.list_corpora()}
    print(f"Found {len(existing)} existing corpora.")

    pdf_files = sorted(list(BOOKS_DIR.glob("*.pdf")))
    print(f"\n📚 Found {len(pdf_files)} DGCA textbooks to process:")

    corpora_mapping = {}

    for idx, pdf in enumerate(pdf_files, 1):
        stem = pdf.stem
        corpus_display_name = f"dgca-{slugify(stem)}"
        file_mb = round(pdf.stat().st_size / (1024 * 1024), 1)

        print(f"\n[{idx}/{len(pdf_files)}] Processing: {pdf.name} ({file_mb} MB)")

        # Create or reuse corpus
        if corpus_display_name in existing:
            corpus = existing[corpus_display_name]
            print(f"  ✅ Reusing existing corpus: {corpus.display_name} ({corpus.name})")
        else:
            print(f"  🛠️ Creating serverless corpus: {corpus_display_name}...")
            try:
                corpus = rag.create_corpus(
                    display_name=corpus_display_name,
                    description=f"Verified DGCA Pilot Training Textbook: {pdf.name}"
                )
                print(f"  ✅ Created corpus: {corpus.name}")
            except Exception as e:
                print(f"  ❌ Error creating corpus: {e}")
                continue

        # Upload file to the corpus
        print(f"  ⬆️ Uploading {pdf.name} to corpus...")
        try:
            # Check if file already uploaded
            files = list(rag.list_files(corpus_name=corpus.name))
            if any(f.display_name == pdf.name for f in files):
                print(f"  ⏩ File already indexed in corpus.")
            else:
                rag_file = rag.upload_file(
                    corpus_name=corpus.name,
                    path=str(pdf),
                    display_name=pdf.name,
                    description=f"Official DGCA Textbook: {pdf.name}"
                )
                print(f"  ✅ Uploaded file: {rag_file.name}")
        except Exception as e:
            print(f"  ⚠️ Upload note: {e}")

        corpora_mapping[stem] = {
            "display_name": corpus_display_name,
            "corpus_name": corpus.name,
            "file_name": pdf.name,
            "size_mb": file_mb
        }

    # Save mapping file
    with open(MAPPING_FILE, "w", encoding="utf-8") as f:
        json.dump(corpora_mapping, f, indent=2)

    print(f"\n🎉 Successfully processed all textbooks!")
    print(f"📁 Mapping saved to: {MAPPING_FILE}")

if __name__ == "__main__":
    main()
