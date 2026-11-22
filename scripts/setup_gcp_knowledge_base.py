"""
Automated GCP Setup Script for Airborne Aviation Assistant.
Uploads the 13 DGCA textbooks to Google Cloud Storage (GCS) and prepares
the knowledge base for Vertex AI Search and Vector Search.
"""

import os
import sys
import glob
from pathlib import Path
from typing import Optional

BASE_DIR = Path(__file__).resolve().parent.parent
BOOKS_DIR = BASE_DIR / "data" / "Books"

def setup_gcs(bucket_name: str, project_id: Optional[str] = None):
    try:
        from google.cloud import storage
    except ImportError:
        print("❌ google-cloud-storage is not installed. Please install it with: pip install google-cloud-storage")
        sys.exit(1)

    print(f"\n🛫 Initializing Google Cloud Storage client for project: {project_id or 'Default'}...")
    client = storage.Client(project=project_id)

    # 1. Check or create bucket
    try:
        bucket = client.get_bucket(bucket_name)
        print(f"✅ Found existing GCS bucket: gs://{bucket_name}")
    except Exception:
        print(f"📦 Creating new GCS bucket: gs://{bucket_name}...")
        bucket = client.create_bucket(bucket_name, location="asia-south1")
        print(f"✅ Created bucket: gs://{bucket_name} in region asia-south1")

    # 2. Upload the 13 DGCA Textbook PDFs
    pdf_files = list(BOOKS_DIR.glob("*.pdf"))
    print(f"\n📚 Found {len(pdf_files)} DGCA textbooks in {BOOKS_DIR}:")
    
    for idx, pdf in enumerate(pdf_files, 1):
        blob_path = f"books/{pdf.name}"
        blob = bucket.blob(blob_path)
        if blob.exists():
            print(f"  [{idx}/{len(pdf_files)}] ⏩ Already uploaded: {pdf.name}")
        else:
            file_mb = round(pdf.stat().st_size / (1024 * 1024), 1)
            print(f"  [{idx}/{len(pdf_files)}] ⬆️ Uploading {pdf.name} ({file_mb} MB)...")
            blob.upload_from_filename(str(pdf))
            print(f"  [{idx}/{len(pdf_files)}] ✅ Uploaded to gs://{bucket_name}/{blob_path}")

    print("\n✨ All 13 DGCA textbooks are synchronized with Google Cloud Storage!")
    print(f"\nNext Steps for Vertex AI Search:")
    print(f"1. In GCP Console -> Vertex AI Search -> Data Stores -> New Data Store")
    print(f"2. Select 'Cloud Storage' -> Source: gs://{bucket_name}/books/*")
    print(f"3. Note your DATA_STORE_ID and set VERTEX_DATA_STORE_ID=<id> in your environment.")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/setup_gcp_knowledge_base.py <bucket_name> [gcp_project_id]")
        print("Example: python scripts/setup_gcp_knowledge_base.py airborne-aviation-books airborne-prod-01")
        sys.exit(1)

    bucket = sys.argv[1]
    proj = sys.argv[2] if len(sys.argv) > 2 else os.environ.get("GOOGLE_CLOUD_PROJECT")
    setup_gcs(bucket, proj)
