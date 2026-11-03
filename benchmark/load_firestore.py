"""Load benchmark collections into Cloud Firestore (or into the local Firestore emulator).

Examples
    # real project: --key is the path of YOUR service-account file (never commit it)
    python load_firestore.py --data-dir dataset_morocco --key /path/to/serviceAccount.json \
        --collections products promos --limit 0

    # local emulator (firebase emulators:start --only firestore), no credentials needed
    python load_firestore.py --data-dir dataset_morocco --emulator 127.0.0.1:8080 --project demo-nosqlinspector

The free plan of Firestore limits the number of writes per day, which is why the paper loads only
products (8,000 documents) and promos (20,000 documents) of ecommerce2 into Firestore.
"""
import argparse
import os
import time

import firebase_admin
from firebase_admin import credentials, firestore

from load_mongodb import COLLECTIONS, read_documents

BATCH = 500  # Firestore maximum per batch


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--key", help="service-account JSON file (omit with --emulator)")
    ap.add_argument("--project", help="Firebase project id (defaults to the one in the key file)")
    ap.add_argument("--emulator", help="host:port of the Firestore emulator")
    ap.add_argument("--collections", nargs="+", default=COLLECTIONS)
    ap.add_argument("--limit", type=int, default=0, help="documents per collection (0 = all)")
    args = ap.parse_args()

    if args.emulator:
        os.environ["FIRESTORE_EMULATOR_HOST"] = args.emulator
        cred = credentials.AnonymousCredentials()
    elif args.key:
        cred = credentials.Certificate(args.key)
    else:
        raise SystemExit("give --key (service-account file) or --emulator")
    firebase_admin.initialize_app(cred, {"projectId": args.project} if args.project else None)
    db = firestore.client()

    for name in args.collections:
        path = os.path.join(args.data_dir, name + ".json")
        if not os.path.exists(path):
            path = os.path.join(args.data_dir, name + ".ndjson")
        t0, total, batch = time.time(), 0, db.batch()
        for i, doc in enumerate(read_documents(path, args.limit), 1):
            doc.pop("_id", None)
            batch.set(db.collection(name).document(), doc)
            if i % BATCH == 0:
                batch.commit()
                batch = db.batch()
            total = i
        batch.commit()
        print(f"{name}: {total:,} documents in {time.time() - t0:.1f} s")


if __name__ == "__main__":
    main()
