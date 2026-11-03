"""Load the benchmark collections into CouchDB (one database per collection).

Examples
    python load_couchdb.py --data-dir dataset_morocco --prefix ecommerce1_ --limit 5000
    python load_couchdb.py --data-dir dataset_morocco --prefix ecommerce2_

CouchDB credentials are read from the environment (COUCHDB_USER, COUCHDB_PASSWORD), with the
development defaults of docker-compose.yml (admin / admin123) when they are not set.
"""
import argparse
import json
import os
import time
import urllib.request
from base64 import b64encode

from load_mongodb import COLLECTIONS, read_documents

BATCH = 5_000


def request(url, auth, method="GET", payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Basic " + b64encode(auth.encode()).decode())
    try:
        with urllib.request.urlopen(req) as r:
            return r.status
    except urllib.error.HTTPError as e:  # 412 = database already exists
        return e.code


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--url", default="http://127.0.0.1:5984")
    ap.add_argument("--prefix", default="ecommerce_", help="CouchDB database name = prefix + collection")
    ap.add_argument("--limit", type=int, default=0, help="documents per collection (0 = all)")
    args = ap.parse_args()

    auth = f"{os.environ.get('COUCHDB_USER', 'admin')}:{os.environ.get('COUCHDB_PASSWORD', 'admin123')}"
    for name in COLLECTIONS:
        path = os.path.join(args.data_dir, name + ".json")
        if not os.path.exists(path):
            path = os.path.join(args.data_dir, name + ".ndjson")
        dbname = args.prefix + name
        request(f"{args.url}/{dbname}", auth, "PUT")
        t0, total, batch = time.time(), 0, []

        def flush():
            nonlocal total, batch
            status = request(f"{args.url}/{dbname}/_bulk_docs", auth, "POST", {"docs": batch})
            if status not in (201, 202):
                raise SystemExit(f"{dbname}: bulk insert failed (HTTP {status})")
            total += len(batch)
            batch = []

        for doc in read_documents(path, args.limit):
            doc.pop("_id", None)  # let CouchDB assign identifiers
            batch.append(doc)
            if len(batch) >= BATCH:
                flush()
        if batch:
            flush()
        print(f"{dbname}: {total:,} documents in {time.time() - t0:.1f} s")


if __name__ == "__main__":
    main()
