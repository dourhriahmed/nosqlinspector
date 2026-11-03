# User guide

This guide walks through the application screen by screen. Installation is described in the
[README](../README.md); to reproduce the results of the paper see [REPRODUCE.md](REPRODUCE.md).

Start the application with `streamlit run app.py` and open <http://localhost:8501>.

## 1. Connect to a database (left panel)

| Field | What to enter |
|---|---|
| Select Language | Interface language (English or French) |
| Database type | MongoDB, CouchDB or Firebase Firestore |
| MongoDB: URI, Database name | for example `mongodb://localhost:27017` and `ecommerce1` |
| CouchDB: URL, user, password | for example `http://localhost:5984`; each CouchDB database is shown as a collection |
| Firestore: credentials file path, or project id + client email + private key | a service-account key of your Firebase project (see below) |
| Document limit (0 = all) | `0` analyzes all documents; a number analyzes the first N documents returned by the database, in its native order (not a random sample) |

Click **Connect and analyze**. The list **Filter collections to analyze** lets you restrict the analysis
to some collections (then click **Apply selection**).

*Firestore credentials.* In the Firebase console open *Project settings > Service accounts > Generate new
private key*. Keep this file private and never commit it: `.gitignore` excludes the usual names.

## 2. Explore a collection

One tab per collection appears at the top. The three counters give the number of analyzed documents, the number
of detected fields (dot-notation paths) and the number of fields present in 100 % of the documents. **Refresh**
re-reads the collection after a change in the database. Four tabs are available:

### Schema & Visualization
A table of the inferred schema (field, observed types with their counts, presence percentage, occurrences)
and a treemap in which rectangles are fields and nested rectangles embedded documents. Colors: green = present
in 100 % of the documents, blue = more than 50 %, grey = rare, orange = mixed types. The schema can be exported
(**Download JSON / CSV**).

### Security Audit
The gauge gives the score (100 minus penalties: 20 critical, 10 high, 5 medium, 2 info); the panel on the right
counts the findings by severity; *Vulnerability details* lists each finding with the rule, the field, the number
of affected documents and a masked example. The report can be downloaded as JSON, CSV or PDF. Ten built-in rules
are applied; you can add yours without touching the code with `custom_rules.json` (see the README).

### Schema Drift
**Save Current Schema as Snapshot** stores the schema with a label. After a change in the database, click
**Refresh**, save a second snapshot, choose the older (A) and newer (B) snapshots and click **Compare**. The
stability score (100 when nothing changed) and the list of changes (field added or removed, type changed, mixed
types, presence dropped) are displayed; **Download Drift Report (JSON)** exports them.

### Data Quality
Click **Run Quality Analysis**. The result gives a score and a grade (A to F), the number of findings by severity,
a findings table (rule, field, number of affected documents, rate, suggestion), a profile of each field and
ready-to-copy MongoDB commands to investigate or fix each finding. The report can be downloaded as CSV or PDF.

## 3. AI assistant (optional)

The round button at the bottom right opens a chat. It runs on a local model served by Ollama
(`ollama pull llama3.2:3b`, then copy `.env.example` to `.env`), so nothing is sent to an external service.
It only receives the structure, counts and findings of your inspection, never document values. If the model
is not available, the chat says so and the rest of the application keeps working.

## 4. Troubleshooting

| Symptom | Likely cause and remedy |
|---|---|
| "Connection failed" with MongoDB | server not started or wrong URI; `docker compose up -d mongodb` starts a local one |
| No collection appears | the database name is wrong (MongoDB) or the user lacks permission (CouchDB, Firestore) |
| `ModuleNotFoundError` | run `pip install -r requirements.txt` inside the virtual environment |
| The assistant does not answer | Ollama is not running or the model is not downloaded (`ollama list`) |
| Very large collections are slow | set a document limit, or analyze a subset of collections |
