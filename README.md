# NoSQLInspector

## Overview

**NoSQL Schema Inspector** is an open-source web-based framework designed for the automatic discovery, visualization, security auditing, and continuous monitoring of document-oriented NoSQL databases.

The system provides a unified environment for analyzing semi-structured data stored in databases such as MongoDB, CouchDB, and Firebase Firestore. It automatically infers hidden schemas, generates interactive structural visualizations, performs rule-based security auditing, evaluates data quality via semantic profiling, and exports analysis reports in multiple formats.

Furthermore, the platform tracks database evolution by monitoring modifications in real-time and comparing snapshots to detect schema drift. It is implemented in Python using Streamlit, integrating interactive visualization libraries and an AI assistant that runs on a **local language model** (Llama served by Ollama), so that no database content is sent to an external AI service.

---

## Quick start

```bash
git clone https://github.com/dourhriahmed/nosqlinspector.git
cd nosqlinspector
python -m venv venv && source venv/bin/activate     # Windows: venv\Scripts\activate
pip install -r requirements.txt
python -m unittest discover -s tests -v              # 15 s check, no database needed
docker compose up -d mongodb                         # optional: a local MongoDB
streamlit run app.py                                 # http://localhost:8501
```

| Document | Content |
|---|---|
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | Screen-by-screen guide of the application |
| [docs/REPRODUCE.md](docs/REPRODUCE.md) | How to regenerate the benchmark and obtain the results of the paper |
| [benchmark/](benchmark/) | Dataset generator, ground truth, database loaders and expected reports |
| [docs/scoring_formulas.md](docs/scoring_formulas.md) | The scoring formulas |
| [docs/table2_evidence.md](docs/table2_evidence.md) | Documentation behind the tool comparison of the paper |

## Main Features

### Automatic Schema Inference

The framework recursively analyzes document collections to identify:

* Field names
* Data types
* Nested document structures
* Array contents
* Field occurrence frequency
* Structural variability across documents

### Interactive Schema Visualization

Discovered schemas are rendered as hierarchical treemaps using Plotly, enabling intuitive exploration of complex document structures through interactive visual analytics.

### Security Auditing Engine

The integrated auditing engine evaluates sampled data against ten predefined security rules, including:

* Plaintext credential exposure
* Personally identifiable information (PII) leakage
* NoSQL injection patterns
* Weak or deprecated hash usage
* Financial information exposure
* Missing audit metadata
* Insecure configuration patterns

The audit module generates:

* Vulnerability findings
* Severity classification
* Rule-based explanations
* A global security score ranging from 0 to 100

#### Adding your own security rules

Users can add rules without touching the code. Copy `custom_rules.example.json` to `custom_rules.json` (same folder as `app.py`, or set the path in the `NOSQL_INSPECTOR_CUSTOM_RULES` environment variable) and edit it. Each rule has an `id`, a `severity` (`CRITICAL`, `HIGH`, `MEDIUM` or `INFO`, which sets the penalty applied to the security score), a `field_regex` (matched against the dotted field path, case-insensitive), a `value_regex` (matched against string values), and a `message` (optional `message_fr`). A finding is raised when at least one value of a matching field matches `value_regex`; if `value_regex` is omitted, any value of a matching field is reported. For example, this rule reports payment-gateway keys stored in a field named `gateway_api_key`:

```json
[
  {
    "id": "GATEWAY_KEY_EXPOSED",
    "severity": "HIGH",
    "field_regex": "gateway_api_key$",
    "value_regex": "^(whsec|sk|pk)_",
    "message": "The field '{field}' stores a payment-gateway key in plaintext."
  }
]
```

Custom findings appear in the Security Audit tab, in the exports and in the score like the built-in ones. Without `custom_rules.json`, only the built-in rules run. The built-in name lists (`PII_FIELDS`, `TOKEN_FIELDS`, `CARD_FIELDS`, ...) at the top of `security_auditor.py` can also be extended directly.

### Sensitive Data Masking

Values identified as sensitive are automatically masked before visualization or export in order to reduce accidental exposure during analysis.

### Report Generation

Analysis results can be exported in multiple formats:

* JSON
* CSV
* PDF

The generated reports summarize inferred schemas, detected vulnerabilities, and security evaluation results.

### Schema Drift Detection

Allows saving schema snapshots and comparing them over time to detect changes (added fields, removed fields, modified types).

### Data Quality (Semantic Profiling)

Evaluates the overall quality and completeness of the data, generating global wellness grades (from A to F).

### Real-Time Change Monitoring

Listens to database modifications live (Change Streams for MongoDB, Real-time listeners for Firestore) and updates the interface automatically.

### AI-Assisted Interpretation

The framework integrates a conversational assistant that runs on a **local large language model (LLM)**. By default it uses a Llama model (`llama3.2:3b`) served on the user's own computer by [Ollama](https://ollama.com), so no API key is required and nothing is sent to an external AI service. The assistant is aware of the inspected database (DBMS, database, collections, document counts, inferred schema, security findings and scores, data-quality results and drift comparisons), so users can simply ask, for example, "how many documents does `orders` have?" or "why is the security score of `customers` low?". It assists users in:

* Understanding audit findings
* Interpreting schema structures
* Identifying remediation strategies
* Explaining detected vulnerabilities

The assistant is optional: all other features work without it. See [Privacy and Local LLM](#privacy-and-local-llm) for details.

### Multi-Database Support

The framework currently supports:

* MongoDB
* CouchDB
* Firebase Firestore

Its modular architecture allows the integration of additional NoSQL systems through the `BaseConnector` abstraction layer.

---

## System Requirements

* Python 3.11 or later
* pip or Conda package manager
* Windows, Linux, or macOS
* Access to a running NoSQL database instance
* *(Optional, for the AI assistant only)* [Ollama](https://ollama.com) with a local model. Indicative resources for the default `llama3.2:3b` model: about 2 GB of disk space and 3–4 GB of free RAM; a GPU is not required (it was tested on a laptop-class Intel Core i7, 8th generation, with 16 GB of RAM and no dedicated GPU). The lighter `llama3.2:1b` (about 1.3 GB) runs on smaller machines but gives weaker answers.

---

## Installation

### 1. Clone the Repository

```bash
git clone https://github.com/dourhriahmed/nosqlinspector.git
cd nosqlinspector
```

### 2. Create a Virtual Environment

#### Linux/macOS

```bash
python -m venv venv
source venv/bin/activate
```

#### Windows

```bash
python -m venv venv
venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

Main dependencies include:

* streamlit
* pymongo
* CouchDB
* google-cloud-firestore and firebase-admin
* pandas
* plotly
* reportlab
* python-dateutil and Pillow
* python-dotenv

The AI assistant needs **no Python package and no API key**: it calls a local LLM through an OpenAI-compatible HTTP API (see step 4).

### 4. Set Up the Local LLM (optional, for the AI assistant)

The assistant runs on a local model so that your data stays on your machine.

1. Install [Ollama](https://ollama.com) (Windows, Linux or macOS). Choose *"No thanks, I'll use Ollama locally"* if it proposes creating an account: an account is only needed for Ollama's hosted models, which this project does not use.
2. Download the model once (internet access is only needed for this step):

```bash
ollama pull llama3.2:3b
```

3. Create a `.env` file from the provided template:

```bash
cp .env.example .env
```

The defaults in `.env.example` are:

```env
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=llama3.2:3b
LLM_API_KEY=ollama
```

`LLM_API_KEY=ollama` is a placeholder value: a local server does not check it. On a very small machine you can use `llama3.2:1b` instead (`ollama pull llama3.2:1b` and `LLM_MODEL=llama3.2:1b`).

**Response time.** The assistant is given a compact summary of your inspection with every question (see [Privacy and Local LLM](#privacy-and-local-llm)). On a CPU-only laptop (Intel Core i7-8550U, 4 cores, 16 GB RAM) with `llama3.2:3b`, we measured roughly 1.5 minutes for a short factual question and about 4 minutes for a long explanation; a GPU or a faster CPU is much quicker, and `llama3.2:1b` is faster but less accurate. Tips:

* Keep the model loaded between questions (it is unloaded after 5 minutes by default): set `OLLAMA_KEEP_ALIVE=30m` before starting Ollama.
* If answers seem to ignore parts of the context, increase Ollama's context window with `OLLAMA_CONTEXT_LENGTH=8192`.
* Ask short, specific questions and name the collection you mean (for example "which fields of `orders` are optional?"); the field list of a collection is only added to the prompt when you name it.

If the model cannot be reached, the chat window displays an explanatory message and the rest of the application keeps working.

---

## Running the Application

Launch the Streamlit application:

```bash
streamlit run app.py
```

The application will be available at:

```text
http://localhost:8501
```

---

## Usage Workflow

1. Select the target database system from the sidebar.
2. Provide the connection URI or authentication credentials.
3. Connect to the database instance.
4. Run schema analysis to discover structures.
5. Evaluate data quality and completeness via the Semantic Profiler.
6. Explore the inferred schema and interactive visualizations.
7. Execute the security audit module.
8. Monitor database modifications live with the Real-Time Change Monitor.
9. Save schema snapshots and compare them over time to detect Schema Drift.
10. Export analysis reports in the desired format.

---

## Privacy and Local LLM

Because the tool inspects databases that may contain sensitive data, the AI assistant is designed to keep data on the user's machine.

**What the assistant receives.** The messages typed in the chat window, the conversation history of the session, and a compact summary of the current inspection: DBMS, database and collection names, document counts, the names, types and presence rates of the detected fields, the security and data-quality scores with their main findings (rule, field, severity, number of affected documents), and drift-comparison results. It never receives document contents or the masked sample values of findings, nor connection credentials. This detailed summary is sent **only when the LLM endpoint is local** (`localhost`/`127.0.0.1`); with any other endpoint only the database type, database name and collection names are sent. Anything a user types or pastes into the chat is processed by the model.

**Where it is processed.** With the default configuration, requests go only to the local Ollama server (`127.0.0.1:11434`). The scores and findings of the schema, security, quality and drift modules are computed by deterministic rules in Python and never by the language model; the assistant only explains and discusses them.

**Optional hosted models.** Changing `LLM_BASE_URL` to a hosted OpenAI-compatible provider sends the chat messages and the names above to that provider. Do this only if your data policy allows it, and never commit an API key to the repository (`.env` is excluded by `.gitignore`).

**How to verify.** Disconnect the computer from the network and use the chat: it still answers. A network monitor (for example Windows Resource Monitor) shows the model traffic going only to `127.0.0.1`.

**Other network activity, for strict offline use.**
* The model download (`ollama pull`) needs internet access once.
* Streamlit usage statistics are disabled in `.streamlit/config.toml`.
* The web interface loads web fonts from Google Fonts and a country-flag font from jsDelivr, which contain no database data; remove the corresponding `@import` and `@font-face` rules in `app.py` and `chatbot.py` for a fully offline deployment.
* The database connectors contact the database servers you configure (for example Firestore is a cloud service).

**Limitations.** Small local models can give imprecise or incorrect answers. Treat the assistant's explanations as guidance and rely on the reported findings and scores.

---

## Project Architecture

```text
nosqlinspector/
├── app.py                  Streamlit application and orchestration layer
├── connectors/             MongoDB, CouchDB and Firestore connectors (BaseConnector interface)
├── schema_inferrer.py      Recursive schema inference engine
├── security_auditor.py     Rule-based security auditing (built-in and custom rules)
├── semantic_profiler.py    Data quality profiling
├── drift_detector.py       Schema snapshots and drift comparison
├── visualizer.py           Treemap generation
├── exporter.py             JSON, CSV and PDF reports
├── chatbot.py              Local-LLM assistant (OpenAI-compatible API)
├── realtime_monitor.py     Live change listener
├── i18n.py                 English / French interface texts
├── custom_rules.example.json  Template for user-defined security rules
├── benchmark/              Generator, ground truth, loaders, expected reports (paper, Section 4)
├── tests/                  Reproducibility smoke test
├── docs/                   User guide, reproduction guide, scoring formulas
├── docker-compose.yml      Local MongoDB and CouchDB for experiments
├── requirements.txt        Pinned dependencies
├── .env.example            Environment template (local LLM)
└── CITATION.cff            Citation metadata
```

---

## Screenshots

### Schema Visualization

<img width="724" height="342" alt="image" src="images/Schema_Visualization.png" />


### Security Audit Dashboard

<img width="727" height="343" alt="image" src="images/Security_Audit.png" />


### Schema Drift

<img width="727" height="343" alt="image" src="images/Schema_Drift.png" />


### Data Quality

<img width="727" height="343" alt="image" src="images/Data_Quality.png" />

---

## License
This project is licensed under the MIT License.
See the [LICENSE](LICENSE) file for details.

---

## Research Citation

If you use this software in academic work, please cite (see also `CITATION.cff`):

```bibtex
@article{dourhri2026nosqlinspector,
  title   = {NoSQLInspector: An Open-Source Inspection Software for Document-Oriented NoSQL Databases},
  author  = {Dourhri, Ahmed and Hanine, Mohamed and Ichahane, My Youssef and Chokri, Zahra and
             Sebban, Hiba and Razzouk, Majda and Alshuhri, Sulieman and Talib, Amir Mohamed},
  journal = {SoftwareX},
  year    = {2026}
}
```

**Archive of version 1.0.0:** <https://doi.org/10.5281/zenodo.22341686>

---

## Authors

Ahmed Dourhri, Mohamed Hanine, My Youssef Ichahane, Zahra Chokri, Hiba Sebban, Majda Razzouk (National School of Applied Sciences, Chouaib Doukkali University, El Jadida, Morocco), Sulieman Alshuhri and Amir Mohamed Talib (Imam Mohammad Ibn Saud Islamic University, Riyadh, Saudi Arabia).

## Contact

For questions, open an issue on GitHub or write to dourhriahmed@gmail.com.
