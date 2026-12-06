"""Add the SAMPLE site safety SOP to the Copilot knowledge base and index it (plus any un-indexed incidents).

    python -m app.scripts.seed_demo_knowledge           # add (or refresh) the sample SOP
    python -m app.scripts.seed_demo_knowledge --clear   # remove it again

The SOP in demo/knowledge/ is written for the demo and says so on every page. It is stored like an
upload (`demo: True`) so the Copilot can cite it; replace it with your site's real SOPs.
Embedding models are downloaded from Hugging Face on the first run (about 200 MB, cached).
"""

from __future__ import annotations

import argparse
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

from pymongo import MongoClient

from app.core.config import get_settings
from app.rag import indexing
from app.services.storage import delete, path_for

SOURCE = Path(__file__).resolve().parents[2] / "demo" / "knowledge" / "site-safety-sop.pdf"
KEY = "documents/demo-site-safety-sop.pdf"
TITLE = "Site PPE and Zone Safety SOP (SAMPLE)"


def clear(db) -> int:
    n = 0
    for doc in db.documents.find({"demo": True}):
        indexing.remove_document(str(doc["_id"]))
        delete(doc["file_key"])
        db.documents.delete_one({"_id": doc["_id"]})
        n += 1
    return n


def seed(db) -> tuple[str, int]:
    clear(db)
    dest = path_for(KEY)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SOURCE, dest)
    res = db.documents.insert_one(
        {
            "title": TITLE,
            "filename": SOURCE.name,
            "content_type": "application/pdf",
            "size": dest.stat().st_size,
            "file_key": KEY,
            "status": "queued",
            "demo": True,
            "uploaded_by": None,
            "uploaded_by_name": "Demo seed",
            "created_at": datetime.now(UTC),
        }
    )
    doc_id = str(res.inserted_id)
    return doc_id, indexing.index_document(db, doc_id)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--clear", action="store_true", help="remove the sample SOP")
    args = parser.parse_args(argv)
    s = get_settings()
    client: MongoClient = MongoClient(s.mongo_uri, tz_aware=True)
    db = client[s.mongo_db]
    try:
        if args.clear:
            print(f"Removed {clear(db)} sample document(s).")
            return 0
        doc_id, chunks = seed(db)
        if not chunks:
            print("The sample SOP could not be indexed. See the log above.", file=sys.stderr)
            return 1
        incidents = indexing.index_incidents(db)
        print(f"Indexed the sample SOP ({chunks} chunks, id {doc_id}) and {incidents} incident(s).")
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())
