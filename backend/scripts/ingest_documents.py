"""Standalone CLI entrypoint for ingesting FinBase PDFs into Pinecone.

Usage:
    python scripts/ingest_documents.py
    python scripts/ingest_documents.py --dry-run
    python scripts/ingest_documents.py --force
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import get_settings
from app.services.ingestion import run_ingestion


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest FinBase PDFs into Pinecone.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run PDF extraction, preprocessing, and chunking without calling Pinecone or loading embeddings.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-process and upsert all documents even if their SHA-256 hash matches the manifest.",
    )
    args = parser.parse_args()

    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )

    try:
        manifest = run_ingestion(settings, force=args.force, dry_run=args.dry_run)
    except Exception as exc:
        logging.getLogger(__name__).error("Ingestion failed: %s", exc)
        return 1

    summary = manifest["summary"]
    print("\n=== FinBase Ingestion Summary ===")
    print(f"Mode:                 {'DRY RUN' if manifest.get('dry_run') else 'LIVE PINECONE UPSERT'}")
    print(f"Documents processed:  {summary['documents_processed']}")
    print(f"Documents skipped:    {summary['documents_skipped_unchanged']}")
    print(f"Total sections:       {summary['total_sections']}")
    print(f"Total chunks:         {summary['total_chunks']}")
    print(f"Total upserted:       {summary['total_upserted']}")
    print("\nPer-document breakdown:")
    for fname, info in sorted(manifest["documents"].items()):
        print(
            f"  - {fname}: {info['document_code']} | cat={info['category']} | "
            f"pages={info['page_count']} | sections={info['section_count']} | "
            f"tables={info['table_count']} | faqs={info['faq_unique_count']}/{info['faq_raw_count']} | "
            f"chunks={info['chunk_count']} | upserted={info['upserted_count']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
