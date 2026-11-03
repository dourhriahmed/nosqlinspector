# Reproducing the results of the paper

This page explains how to regenerate the benchmark of Section 4 of the paper and obtain the reported
numbers. Everything is deterministic (seed 42). The inspection scores are computed by rules in Python,
never by the language model, so the AI assistant is not needed to reproduce any result.

## 0. What you need

| For | You need |
|---|---|
| Step 1 (quick check, 15 s) | Python 3.11+ and `pip install -r requirements.txt` |
| Steps 2-4 (ecommerce1) | + a MongoDB server (`docker compose up -d mongodb`) |
| Step 5 (ecommerce2, 5.8 M documents) | + about 2 GB of free disk space and about 2 hours for the load |
| Step 6 (CouchDB, Firestore) | + CouchDB (`docker compose up -d couchdb`); for Firestore a project or the emulator |

The development database passwords of `docker-compose.yml` (`admin` / `admin123`) are for local
experiments only.

## 1. Quick check without any database

```bash
python -m unittest discover -s tests -v
```

The test regenerates 2 % of the benchmark and checks values that the paper reports for the same
collections: **products** 24 field paths and security score **93** (1 MEDIUM, 1 INFO) and
**customers** 17 field paths and score **35** (1 CRITICAL, 4 HIGH, 1 MEDIUM) (Tables 4 and 5). It also
checks the stability score of two identical schemas (100) and the detection of a removed field.

## 2. Generate the dataset

```bash
python benchmark/generate_dataset.py --out dataset_morocco            # seed 42, full size (about 4 min, 1.8 GB)
python benchmark/generate_dataset.py --scale 0.01 --out dataset_small # 1 % for a quick try
```

The full dataset has 5,828,000 documents (customers 300,000, products 8,000, promos 20,000, orders
2,000,000, payments 1,800,000, shipping 1,700,000). The log of the run used in the paper is in
`benchmark/generation_log.txt`, and the sizes and the number of injected anomalies of each type are in
`benchmark/dataset_manifest.json`. All personal data, keys and bank identifiers are fake.

## 3. Load ecommerce1 (30,000 documents) into MongoDB

ecommerce1 is the first 5,000 documents of each collection.

```bash
python benchmark/load_mongodb.py --data-dir dataset_morocco --db ecommerce1 --limit 5000
```

## 4. Run the inspection and compare with the paper

```bash
streamlit run app.py
```

In the sidebar choose MongoDB, `mongodb://localhost:27017`, database `ecommerce1`, **document limit 0**
(all documents), then *Connect and analyze*. For each collection, open *Security Audit*, *Data Quality*
(button *Run Quality Analysis*) and read the scores:

| Collection | Field paths | Security score | Quality score |
|---|---|---|---|
| customers | 17 | 35 | 82 (B) |
| orders | 17 | 93 | 38 (F) |
| payments | 16 | 33 | 99 (A) |
| products | 24 | 93 | 81 (B) |
| promos | 10 | 78 | 60 (C) |
| shipping | 14 | 98 | 92 (A) |
| **Total** | **98** | 19 security findings | 28 quality findings |

The reports obtained in the paper (schema JSON, security PDF, quality PDF for each collection) are in
`benchmark/expected_results/`; you can compare your exports with them. In `payments_schema.json` the example values of the fake key fields (`gateway_api_key`, `api_key`, `secret_key`) are replaced by `[REDACTED]`, because the generated fake keys have the format of real payment-gateway keys and trigger secret scanners.

**Detection against the injected anomalies (Table 7).** The ground truth lists every injected anomaly
(`benchmark/ground_truth.ndjson`: collection, document id, field, issue). The anomalies of ecommerce1
are counted with:

```bash
python benchmark/count_ground_truth.py --data-dir dataset_morocco --first 5000     # 594 anomalies
```

Table 7 compares these counts with the findings shown by the application (for example, 22 weak MD5 hashes
and 11 stored CVVs are reported with exactly these counts). The paper reports 291 of the 594 anomalies
detected in the correct category (88.4 % of the 329 single-field anomalies, none of the 265 cross-field and
cross-collection ones). The comparison of the findings with the ground truth was done by matching the
findings of each report with the categories of the ground truth; no script automates it.

## 5. ecommerce2 (5,828,000 documents)

```bash
python benchmark/load_mongodb.py --data-dir dataset_morocco --db ecommerce2
```

Analyze with document limit 0. The paper reports the loading times (1 h 53 min on MongoDB) and the analysis
times per collection (Tables 9 and 10); they depend on the machine. The paper's measurements were made on an
Intel Core i7-12700H laptop with Windows 11.

Note: Section 4.2 of the paper mentions six field paths of ecommerce2 that are not in ecommerce1
(`manufacturer.name`, `manufacturer.country`, `reviews.average` in products, `preferred_language` in customers,
`longitude` and `latitude` in shipping). The generator released here (`generate_dataset.py`, seed 42) does not
produce them: the data it generates has the same 98 field paths at every scale. The numbers of Tables 4 to 7
concern ecommerce1, which this generator reproduces.

## 6. CouchDB and Firestore

```bash
docker compose up -d couchdb
python benchmark/load_couchdb.py --data-dir dataset_morocco --prefix ecommerce1_ --limit 5000
```

In the application choose *CouchDB*, URL `http://localhost:5984`, user and password, and analyze the
databases `ecommerce1_*` (CouchDB databases play the role of collections). The schema, the findings and the
scores are identical to those of MongoDB.

For Firestore, either use your own project (a service-account file passed with `--key`; never commit it) or
the local emulator:

```bash
python benchmark/load_firestore.py --data-dir dataset_morocco --key /path/to/serviceAccount.json --limit 5000
python benchmark/load_firestore.py --data-dir dataset_morocco --emulator 127.0.0.1:8080 --project demo-nosqlinspector --limit 5000
```

The free plan of Firestore limits the daily writes, which is why only products and promos of ecommerce2 are
loaded into Firestore in the paper. Write and read times in Table 8 depend on the network when the cloud
service is used.

## 7. Schema drift (Section 4.4)

Open the *Schema Drift* tab of a collection, click *Save Current Schema as Snapshot* (label `baseline`),
modify the collection (for example remove a field with `db.products.updateMany({}, {$unset: {supplier: ""}})`),
click *Refresh*, save a second snapshot, select the two snapshots and click *Compare*. Snapshots are stored in
`snapshots.json` next to `app.py`.
