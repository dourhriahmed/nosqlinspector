"""Count the injected anomalies of the benchmark (the "Injected" column of Table 7 of the paper).

ground_truth.ndjson lists every anomaly injected by the generator (collection, document id, field,
issue). ecommerce1 is made of the first N documents of each collection, so the anomalies that belong
to it are those whose document is among them.

Examples
    python count_ground_truth.py --data-dir dataset_morocco --first 5000   # ecommerce1: 594 anomalies
    python count_ground_truth.py --data-dir dataset_morocco                # complete dataset: 116,631
"""
import argparse
import collections
import json
import os

from load_mongodb import COLLECTIONS, read_documents

ID_FIELD = {"customers": "customer_id", "orders": "order_id", "payments": "payment_id",
            "products": "product_id", "promos": "promo_id", "shipping": "shipping_id"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", required=True, help="folder with the generated collections")
    ap.add_argument("--ground-truth", default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                           "ground_truth.ndjson"))
    ap.add_argument("--first", type=int, default=0, help="keep the first N documents of each collection (0 = all)")
    args = ap.parse_args()

    keep = None
    if args.first:
        keep = {}
        for name in COLLECTIONS:
            path = os.path.join(args.data_dir, name + ".json")
            if not os.path.exists(path):
                path = os.path.join(args.data_dir, name + ".ndjson")
            keep[name] = {d[ID_FIELD[name]] for d in read_documents(path, args.first)}

    counts = collections.Counter()
    with open(args.ground_truth, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            coll = "promos" if r["collection"] == "promo" else r["collection"]  # the file says "promo"
            if keep is None or r["id"] in keep[coll]:
                counts[(coll, r["issue"])] += 1

    for (coll, issue), n in sorted(counts.items()):
        print(f"{coll:<10} {issue:<28} {n:>8,}")
    print(f"{'TOTAL':<39} {sum(counts.values()):>8,}")


if __name__ == "__main__":
    main()
