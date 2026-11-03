"""Load the benchmark collections into MongoDB.

The generator (generate_dataset.py) writes one JSON document per line, inside a JSON array
(or as NDJSON with --format ndjson). This loader streams the files, so even the 600 MB
orders file does not have to fit in memory.

Examples
    # ecommerce1: the first 5,000 documents of each collection (30,000 documents)
    python load_mongodb.py --data-dir dataset_morocco --db ecommerce1 --limit 5000

    # ecommerce2: the complete dataset (5,828,000 documents at scale 1.0)
    python load_mongodb.py --data-dir dataset_morocco --db ecommerce2
"""
import argparse
import json
import os
import time

from pymongo import MongoClient

COLLECTIONS = ["customers", "products", "promos", "orders", "payments", "shipping"]
BATCH = 10_000


def read_documents(path, limit=0):
    """Yield the documents of a one-document-per-line JSON array or NDJSON file."""
    n = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip().rstrip(",")
            if line in ("", "[", "]"):
                continue
            yield json.loads(line)
            n += 1
            if limit and n >= limit:
                return


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", required=True, help="folder holding customers.json, orders.json, ...")
    ap.add_argument("--uri", default="mongodb://localhost:27017")
    ap.add_argument("--db", required=True, help="target database name")
    ap.add_argument("--limit", type=int, default=0, help="documents per collection (0 = all)")
    ap.add_argument("--drop", action="store_true", help="drop each target collection first")
    args = ap.parse_args()

    db = MongoClient(args.uri)[args.db]
    for name in COLLECTIONS:
        path = os.path.join(args.data_dir, name + ".json")
        if not os.path.exists(path):
            path = os.path.join(args.data_dir, name + ".ndjson")
        if args.drop:
            db[name].drop()
        t0, total, batch = time.time(), 0, []
        for doc in read_documents(path, args.limit):
            batch.append(doc)
            if len(batch) >= BATCH:
                db[name].insert_many(batch)
                total += len(batch)
                batch = []
        if batch:
            db[name].insert_many(batch)
            total += len(batch)
        print(f"{name}: {total:,} documents in {time.time() - t0:.1f} s")


if __name__ == "__main__":
    main()
