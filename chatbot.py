"""
chatbot.py - Floating AI assistant widget (local LLM via an OpenAI-compatible API, Ollama by default) for Streamlit.
Uses st.components.v1.html to inject the widget into the parent page DOM,
because st.markdown silently strips <script> tags.
Call render_chatbot() once at the bottom of app.py.
"""

import os
import json
from html import escape as html_escape
from urllib.parse import urlparse
import streamlit.components.v1 as components
from dotenv import load_dotenv

load_dotenv()


CHATBOT_TEXTS = {
    "English": {
        "toggle_title": "NoSQL AI Assistant",
        "welcome": "Hello! I am your NoSQL assistant. Ask me questions about your schemas, security audits, or how to use the application.",
        "placeholder": "Ask your question...",
        "error_prefix": "Error: ",
        "unreachable": "The AI assistant could not reach its language model at {url}. Start your local LLM (e.g. 'ollama serve' and 'ollama pull {model}') or set LLM_BASE_URL / LLM_MODEL / LLM_API_KEY in your .env file. The rest of the application works without it."
    },
    "Français": {
        "toggle_title": "Assistant IA NoSQL",
        "welcome": "Bonjour ! Je suis votre assistant NoSQL. Posez-moi des questions sur vos schémas, vos audits de sécurité, ou l'utilisation de l'application.",
        "placeholder": "Posez votre question...",
        "error_prefix": "Erreur: ",
        "unreachable": "L'assistant IA n'a pas pu joindre son modèle de langage à l'adresse {url}. Démarrez votre LLM local (ex. 'ollama serve' puis 'ollama pull {model}') ou renseignez LLM_BASE_URL / LLM_MODEL / LLM_API_KEY dans votre fichier .env. Le reste de l'application fonctionne sans l'assistant."
    }
}


LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
# Kept small: Ollama's default context window is only a few thousand tokens and
# prompt processing is slow on a CPU, so field lists are capped per collection.
FIELDS_CHAR_BUDGET = 1500
_SEV_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "INFO": 3}

SCORING_NOTES = (
    "Scoring rules of the app (use them to explain a score): "
    "Security score = 100 - (20 per CRITICAL + 10 per HIGH + 5 per MEDIUM + 2 per INFO finding), minimum 0; "
    "70 or more is good, 40 to 69 medium, below 40 dangerous. "
    "Data quality score = 100 minus capped deductions (CRITICAL 15 each, max 40; HIGH 8 each, max 25; "
    "MEDIUM 3 each, max 20; INFO 1 each, max 10), minimum 5; grade A >= 90, B >= 75, C >= 60, D >= 40, F below 40. "
    "Schema drift stability compares two snapshots: 40 points if no CRITICAL change, 30 if no HIGH, "
    "20 if no MEDIUM, 10 if the number of fields is unchanged (100 if nothing changed). "
    "Field presence % = documents containing the field / documents analysed."
)

ANSWER_RULES = (
    "ANSWER RULES: Answer questions about the user's database only from the CONTEXT below. "
    "If the CONTEXT does not contain the requested information (for example document values, or an analysis "
    "that has not been run yet), say that you do not have it and, when useful, tell the user which tab or "
    "button of the app provides it. Never invent numbers, names or findings; quote numbers exactly as given. "
    "Document values are not available to you, only the structure, counts and findings listed in the CONTEXT. "
    "The app interface is: a sidebar with the connection settings (database type, URI or credentials, database name, "
    "document limit, Connect and analyze button, collection filter), and for each collection four tabs: "
    "Schema & Visualization, Security Audit, Schema Drift, Data Quality. Never mention any other tab, button or menu."
)


def is_local_endpoint(url):
    """True when the LLM endpoint runs on this machine (data never leaves it)."""
    try:
        return (urlparse(url).hostname or "").lower() in LOCAL_HOSTS
    except ValueError:
        return False


def collect_chat_context(state):
    """Gather the facts displayed in the app (from st.session_state) for the assistant."""
    collections = {}
    for name in state.get("selected_collections") or []:
        data = dict(state.get(f"ctx_data_{name}") or {})
        if data:
            report = state.get(f"quality_report_{name}")
            if report is not None:
                counts = {}
                for f in report.findings:
                    counts[f.severity] = counts.get(f.severity, 0) + 1
                top = sorted(
                    report.findings,
                    key=lambda f: (_SEV_ORDER.get(f.severity, 9), -f.affected_rate),
                )[:6]
                data["quality"] = {
                    "score": report.quality_score,
                    "grade": report.grade,
                    "counts": counts,
                    "top": [
                        {"severity": f.severity, "rule": f.rule_name,
                         "field": f.field_path, "rate": round(f.affected_rate, 1)}
                        for f in top
                    ],
                }
            drift = state.get(f"ctx_drift_{name}")
            if drift:
                data["drift"] = drift
        collections[name] = data
    return {"limit": state.get("limit") or 0, "collections": collections}


def _security_breakdown(summary):
    """Exact deductions of the security score, so the model quotes them instead of computing."""
    from security_auditor import PENALTY
    parts, total = [], 0
    for sev in ("CRITICAL", "HIGH", "MEDIUM", "INFO"):
        n = summary.get(sev, 0)
        if n:
            parts.append(f"{n} {sev} x {PENALTY[sev]} = {n * PENALTY[sev]}")
            total += n * PENALTY[sev]
    return (", ".join(parts) or "no deduction") + f"; total deduction {total}"


def _quality_breakdown(counts):
    """Exact (capped) deductions of the data-quality score."""
    rules = (("CRITICAL", 15, 40), ("HIGH", 8, 25), ("MEDIUM", 3, 20), ("INFO", 1, 10))
    parts, total = [], 0
    for sev, weight, cap in rules:
        n = counts.get(sev, 0)
        if n:
            ded = min(cap, n * weight)
            parts.append(f"{n} {sev} x {weight} = {n * weight}" + (f" capped at {cap}" if n * weight > cap else ""))
            total += ded
    return (", ".join(parts) or "no deduction") + f"; total deduction {total}"


def format_context(context, dbms, database, lang="English"):
    """Compact description of the inspection: (summary text, {collection: field-list line})."""
    colls = context.get("collections", {})
    limit = context.get("limit") or 0
    head = f"DBMS: {dbms}\n"
    if database:
        head += f"Database name: {database}\n"
    head += f"Interface language: {lang}\n"
    head += "Connection URI and credentials: not available to you (kept private).\n"
    head += f"Collections inspected ({len(colls)}): {', '.join(colls)}\n"
    if limit:
        head += (
            f"A document limit of {limit} per collection is set: only the first {limit} documents returned "
            "by the database are analysed (not a random sample), so scores and field statistics describe that subset."
        )
    else:
        head += "No document limit: all documents of each collection are analysed."

    blocks = []
    for name, c in colls.items():
        if not c:
            blocks.append([f"- Collection {name}: no data loaded."])
            continue
        line = f"- Collection {name}: {c.get('analysed_docs', 0)} documents analysed"
        if c.get("total_docs") is not None:
            line += f" out of {c['total_docs']} in the database"
        fields = c.get("fields")
        if fields is not None:
            perfect = sum(1 for f in fields if f[2] == 100)
            mixed = sum(1 for f in fields if len(f[1]) > 1)
            line += (f"; {len(fields)} fields detected ({perfect} present in 100% of documents, "
                     f"{mixed} with mixed types)")
        lines = [line + "."]

        sec = c.get("security")
        if sec:
            s = sec["summary"]
            text = (f"  Security audit: score {sec['score']}/100 (CRITICAL {s.get('CRITICAL', 0)}, "
                    f"HIGH {s.get('HIGH', 0)}, MEDIUM {s.get('MEDIUM', 0)}, INFO {s.get('INFO', 0)})")
            if sec["top"]:
                text += "; main findings: " + "; ".join(
                    f"{t['severity']} {t['rule']} on {t['field']} ({t['affected_docs']} docs)" for t in sec["top"]
                )
            text += ". Score calculation: " + _security_breakdown(s)
            lines.append(text + ".")

        q = c.get("quality")
        if q:
            cnt = q["counts"]
            text = (f"  Data quality: score {q['score']}/100, grade {q['grade']} "
                    f"(CRITICAL {cnt.get('CRITICAL', 0)}, HIGH {cnt.get('HIGH', 0)}, "
                    f"MEDIUM {cnt.get('MEDIUM', 0)}, INFO {cnt.get('INFO', 0)})")
            if q["top"]:
                text += "; main findings: " + "; ".join(
                    f"{t['severity']} {t['rule']} on {t['field']} ({t['rate']}% of docs)" for t in q["top"]
                )
            text += ". Score calculation: " + _quality_breakdown(cnt)
            lines.append(text + ".")
        else:
            lines.append("  Data quality: not run yet (the user must click the quality analysis button in the Data Quality tab).")

        if c.get("snapshots") is not None:
            text = f"  Schema drift: {c['snapshots']} snapshot(s) saved"
            d = c.get("drift")
            if d:
                text += f"; last comparison: stability {d['stability']}/100, {d['changes']} change(s)"
                if d.get("patterns"):
                    text += f", patterns: {', '.join(d['patterns'])}"
            else:
                text += "; no comparison run yet"
            lines.append(text + ".")
        blocks.append(lines)

    # Field lists are long, so they are kept apart and only sent for the collections
    # the user names in a question (see buildSys in the widget script).
    fields_map = {}
    for name, c in colls.items():
        fields = (c or {}).get("fields")
        if not fields:
            continue
        # Most informative first: mixed types, then rarer fields, then the always-present ones.
        ordered = sorted(fields, key=lambda f: (0 if len(f[1]) > 1 else 1, f[2] if f[2] < 100 else 101, f[0]))
        prefix = f"  Fields of {name} (name:types:presence%): "
        parts, size = [], len(prefix)
        for f in ordered:
            item = f"{f[0]}:{'/'.join(f[1])}:{f[2]:g}%"
            if size + len(item) + 2 > FIELDS_CHAR_BUDGET:
                break
            parts.append(item)
            size += len(item) + 2
        rest = len(ordered) - len(parts)
        fields_map[name] = prefix + ", ".join(parts) + (f" (+{rest} more fields not listed)" if rest else "") + "."

    head += " The field list of a collection is added below only when the user names that collection in the question."
    return head + "\n" + "\n".join(x for b in blocks for x in b), fields_map


def render_chatbot(lang="English", dbms=None, database=None, collections=None, context=None):
    """Inject the floating chatbot widget into the Streamlit parent page.

    dbms/database/collections describe the database currently inspected.
    context (see collect_chat_context) carries the counts, schema, security,
    quality and drift results; it is sent to the model only when the LLM
    endpoint is local, so that no database information reaches a third party.
    """
    base_url = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1").rstrip("/")
    model = os.getenv("LLM_MODEL", "llama3.2:3b")
    api_key = os.getenv("LLM_API_KEY", "ollama")
    texts = CHATBOT_TEXTS.get(lang, CHATBOT_TEXTS["English"])
    model_html = html_escape(model)
    llm_url_json = json.dumps(base_url + "/chat/completions")
    llm_model_json = json.dumps(model)
    llm_key_json = json.dumps(api_key)
    unreachable_json = json.dumps(
        texts["unreachable"].format(url=base_url, model=model)
    )

    ctx_fields = {}
    if dbms and context and is_local_endpoint(base_url):
        context_base, ctx_fields = format_context(context, dbms, database, lang)
    elif dbms:
        context_base = f"The user is currently connected to a {dbms} database"
        if database:
            context_base += f" named '{database}'"
        if collections:
            context_base += f", and is inspecting these collections: {', '.join(collections)}"
        context_base += ". No counts, schema or analysis results are available to you."
    else:
        context_base = "The user is not currently connected to any database yet."

    # The prompt is assembled in the browser for each question (buildSys):
    # always the head + context summary, plus the scoring notes, the usage steps and the
    # field lists only when the question needs them. This keeps prompts short, which
    # matters because prompt processing is slow on a CPU.
    sys_head = (
        "You are 'NoSQL Inspector AI', a helpful assistant embedded in the 'NoSQL Schema Inspector' app. "
        "The app analyzes NoSQL databases (MongoDB, CouchDB, Firestore): schema inference and visualization, "
        "security auditing (score 0-100), schema drift detection between snapshots, data quality profiling "
        "(grade A to F), and report export (JSON, CSV, PDF). "
        "If asked about something unrelated, politely say this app focuses on NoSQL schema and security analysis. "
        "Be concise unless asked for details. "
        f"{ANSWER_RULES}\n\nCONTEXT:\n"
    )
    block_scoring = "\n" + SCORING_NOTES
    block_workflow = (
        "\nHow to use the app: Step 1: select the target database in the sidebar. "
        "Step 2: enter the connection details: MongoDB needs the connection URI (e.g. mongodb://localhost:27017) and the database name; "
        "CouchDB needs the URL (e.g. http://localhost:5984), username and password; "
        "Firestore needs the path to the serviceAccountKey.json file or the Firebase project ID, client email and private key. "
        "Step 3: click Connect and analyze. Step 4: explore the schema visualizations, run the security audit, "
        "compare snapshots in Schema Drift, run the Data Quality analysis. Step 5: export reports."
    )
    sys_tail = f"\n\nYou MUST reply in the user's selected language: {lang}."
    # json.dumps escapes quotes/backticks so a database or collection name
    # containing them can't break out of the JS string literals below.
    sys_head_json = json.dumps(sys_head)
    ctx_base_json = json.dumps(context_base)
    ctx_fields_json = json.dumps(ctx_fields)
    block_scoring_json = json.dumps(block_scoring)
    block_workflow_json = json.dumps(block_workflow)
    sys_tail_json = json.dumps(sys_tail)

    # Full self-contained HTML page rendered in a 0-height iframe.
    # JS reaches into window.parent.document to inject the widget into the
    # actual Streamlit page so position:fixed works correctly.
    html = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body>
<script>
(function() {{
  var doc = window.parent.document;

  // ── Remove any previous instance (Streamlit re-renders) ──────────────────
  var old = doc.getElementById('nsi-chatbot-root');
  if (old) {{ old.remove(); }}
  if (window.parent._chatbotListenersAttached) {{
    window.parent._chatbotListenersAttached = false;
  }}

  // ── Inject <style> into parent <head> ────────────────────────────────────
  var styleId = 'nsi-chatbot-style';
  if (!doc.getElementById(styleId)) {{
    var style = doc.createElement('style');
    style.id = styleId;
    style.textContent = `
      @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

      #nsi-chatbot-root * {{ box-sizing: border-box; font-family: 'Inter', sans-serif; }}

      /* Toggle button */
      #nsi-chatbot-toggle {{
        position: fixed;
        bottom: 28px; right: 28px;
        width: 58px; height: 58px;
        border-radius: 50%;
        background: linear-gradient(135deg,#6366f1,#a855f7);
        border: none; cursor: pointer;
        box-shadow: 0 6px 24px rgba(99,102,241,0.55);
        display: flex; align-items: center; justify-content: center;
        z-index: 999999;
        transition: transform .2s, box-shadow .2s;
        animation: nsiPulse 2.8s ease infinite;
      }}
      #nsi-chatbot-toggle:hover {{
        transform: scale(1.1);
        box-shadow: 0 10px 32px rgba(139,92,246,.7);
        animation: none;
      }}
      @keyframes nsiPulse {{
        0%,100% {{ box-shadow: 0 6px 24px rgba(99,102,241,.55); }}
        50%      {{ box-shadow: 0 6px 32px rgba(139,92,246,.85), 0 0 0 10px rgba(99,102,241,.1); }}
      }}

      /* Panel */
      #nsi-chatbot-panel {{
        position: fixed;
        bottom: 100px; right: 28px;
        width: 370px; height: 520px;
        background: rgba(255,255,255,0.96);
        backdrop-filter: blur(28px);
        border: 1px solid rgba(226, 232, 240, 1);
        border-radius: 18px;
        box-shadow: 0 24px 64px rgba(0,0,0,.15), inset 0 1px 0 rgba(255,255,255,.5);
        display: flex; flex-direction: column;
        z-index: 999998;
        overflow: hidden;
        transition: opacity .25s, transform .25s, width .3s ease, height .3s ease;
        transform-origin: bottom right;
      }}
      #nsi-chatbot-panel.nsi-expanded {{
        width: 800px;
        height: 85vh;
        max-width: 95vw;
      }}
      #nsi-chatbot-panel.nsi-hidden {{
        opacity: 0; transform: scale(.88); pointer-events: none;
      }}

      /* Header */
      #nsi-chatbot-header {{
        padding: 14px 16px;
        background: linear-gradient(135deg,#f8fafc,#f1f5f9);
        border-bottom: 1px solid #e2e8f0;
        display: flex; align-items: center; gap: 10px; flex-shrink: 0;
      }}
      .nsi-avatar {{
        width:36px; height:36px; border-radius:50%;
        background: linear-gradient(135deg,#6366f1,#a855f7);
        display:flex; align-items:center; justify-content:center;
        flex-shrink:0;
        box-shadow: 0 0 10px rgba(99,102,241,.2);
      }}
      .nsi-avatar svg {{ display:block; }}
      .nsi-hinfo {{ flex:1; }}
      .nsi-htitle {{ font-size:14px; font-weight:700; color:#0f172a; margin:0; }}
      .nsi-hsub   {{ font-size:11px; color:#64748b; margin:0; }}
      .nsi-dot {{
        width:7px; height:7px; border-radius:50%;
        background:#22c55e; box-shadow:0 0 6px #22c55e;
        animation: nsiBlink 2s ease infinite;
      }}
      @keyframes nsiBlink {{ 0%,100%{{opacity:1}} 50%{{opacity:.3}} }}
      #nsi-chatbot-close, #nsi-chatbot-resize {{
        background:rgba(0,0,0,.04); border:none; border-radius:8px;
        color:#64748b; cursor:pointer;
        width:28px; height:28px; font-size:16px;
        display:flex; align-items:center; justify-content:center;
        transition: background .2s, color .2s;
      }}
      #nsi-chatbot-close:hover {{ background:rgba(239,68,68,.1); color:#ef4444; }}
      #nsi-chatbot-resize:hover {{ background:rgba(99,102,241,.1); color:#6366f1; }}

      /* Messages */
      #nsi-chatbot-msgs {{
        flex:1; overflow-y:auto; padding:14px;
        display:flex; flex-direction:column; gap:10px;
        scroll-behavior:smooth;
      }}
      #nsi-chatbot-msgs::-webkit-scrollbar {{ width:4px; }}
      #nsi-chatbot-msgs::-webkit-scrollbar-thumb {{ background:rgba(139,92,246,.4); border-radius:4px; }}

      .nsi-bubble {{
        max-width:85%; padding:10px 14px; border-radius:14px;
        font-size:13px; line-height:1.55;
        animation: nsiBubble .22s ease;
        word-wrap: break-word; white-space: pre-wrap;
      }}
      @keyframes nsiBubble {{ from{{opacity:0;transform:translateY(7px)}} to{{opacity:1;transform:translateY(0)}} }}
      .nsi-bubble.user {{
        background:linear-gradient(135deg,#6366f1,#8b5cf6);
        color:#fff; align-self:flex-end;
        border-bottom-right-radius:4px;
        box-shadow:0 4px 12px rgba(99,102,241,.2);
      }}
      .nsi-bubble.bot {{
        background:#ffffff;
        border:1px solid #e2e8f0;
        color:#0f172a; align-self:flex-start;
        border-bottom-left-radius:4px;
        box-shadow:0 2px 6px rgba(0,0,0,.05);
      }}
      .nsi-typing {{
        display:flex; gap:4px; align-items:center;
        padding:12px 14px;
        background:#ffffff;
        border:1px solid #e2e8f0;
        border-radius:14px; border-bottom-left-radius:4px;
        align-self:flex-start;
      }}
      .nsi-typing span {{
        width:6px; height:6px; background:#8b5cf6;
        border-radius:50%; animation:nsiDot 1.2s ease infinite;
      }}
      .nsi-typing span:nth-child(2){{animation-delay:.2s}}
      .nsi-typing span:nth-child(3){{animation-delay:.4s}}
      @keyframes nsiDot {{
        0%,60%,100%{{transform:translateY(0);opacity:.5}}
        30%{{transform:translateY(-5px);opacity:1}}
      }}

      /* Input area */
      #nsi-chatbot-footer {{
        padding:12px 14px;
        border-top:1px solid #e2e8f0;
        display:flex; gap:8px; flex-shrink:0;
        background:#f8fafc;
      }}
      #nsi-chatbot-input {{
        flex:1;
        background:#ffffff;
        border:1px solid #cbd5e1;
        border-radius:10px; padding:10px 12px;
        color:#0f172a; font-size:13px;
        outline:none; resize:none;
        transition: border-color .2s, box-shadow .2s;
        max-height:100px;
      }}
      #nsi-chatbot-input:focus {{
        border-color:#8b5cf6;
        box-shadow:0 0 0 3px rgba(139,92,246,.15);
      }}
      #nsi-chatbot-input::placeholder {{ color:#94a3b8; }}
      #nsi-chatbot-send {{
        width:40px; height:40px; flex-shrink:0; align-self:flex-end;
        background:linear-gradient(135deg,#6366f1,#a855f7);
        border:none; border-radius:10px; cursor:pointer; color:#fff;
        display:flex; align-items:center; justify-content:center;
        transition:transform .2s, box-shadow .2s;
      }}
      #nsi-chatbot-send:hover {{ transform:scale(1.08); box-shadow:0 4px 14px rgba(139,92,246,.5); }}
      #nsi-chatbot-send:disabled {{ opacity:.45; cursor:not-allowed; transform:none; }}
    `;
    doc.head.appendChild(style);
  }}

  // ── Build widget HTML and insert into parent body ─────────────────────────
  var root = doc.createElement('div');
  root.id = 'nsi-chatbot-root';
  root.innerHTML = `
    <button id="nsi-chatbot-toggle" title="{texts['toggle_title']}">
      <svg xmlns="http://www.w3.org/2000/svg" width="26" height="26" fill="none"
           stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
      </svg>
    </button>

    <div id="nsi-chatbot-panel" class="nsi-hidden">
      <div id="nsi-chatbot-header">
        <div class="nsi-avatar">
          <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none"
               stroke="white" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <!-- Head -->
            <rect x="4" y="7" width="16" height="12" rx="3" ry="3"/>
            <!-- Antenna -->
            <line x1="12" y1="7" x2="12" y2="3"/>
            <circle cx="12" cy="2.5" r="1" fill="white" stroke="none"/>
            <!-- Eyes -->
            <circle cx="9" cy="12" r="1.2" fill="white" stroke="none"/>
            <circle cx="15" cy="12" r="1.2" fill="white" stroke="none"/>
            <!-- Mouth -->
            <path d="M9 15.5 Q12 17.5 15 15.5" stroke-width="1.5" fill="none"/>
          </svg>
        </div>
        <div class="nsi-hinfo">
          <div class="nsi-htitle">NoSQL Inspector AI</div>
          <div class="nsi-hsub">Model: {model_html}</div>
        </div>
        <div class="nsi-dot"></div>
        <button id="nsi-chatbot-resize" title="Expand/Collapse">
          <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 3 21 3 21 9"></polyline><polyline points="9 21 3 21 3 15"></polyline><line x1="21" y1="3" x2="14" y2="10"></line><line x1="3" y1="21" x2="10" y2="14"></line></svg>
        </button>
        <button id="nsi-chatbot-close">✕</button>
      </div>

      <div id="nsi-chatbot-msgs">
        <div class="nsi-bubble bot">
          {texts['welcome']}
        </div>
      </div>

      <div id="nsi-chatbot-footer">
        <textarea id="nsi-chatbot-input" rows="1"
          placeholder="{texts['placeholder']}"></textarea>
        <button id="nsi-chatbot-send">
          <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none"
               stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
            <line x1="22" y1="2" x2="11" y2="13"/>
            <polygon points="22 2 15 22 11 13 2 9 22 2"/>
          </svg>
        </button>
      </div>
    </div>
  `;
  doc.body.appendChild(root);

  // ── Wire up interactivity ─────────────────────────────────────────────────
  var toggle  = doc.getElementById('nsi-chatbot-toggle');
  var panel   = doc.getElementById('nsi-chatbot-panel');
  var closeBtn= doc.getElementById('nsi-chatbot-close');
  var resizeBtn = doc.getElementById('nsi-chatbot-resize');
  var input   = doc.getElementById('nsi-chatbot-input');
  var sendBtn = doc.getElementById('nsi-chatbot-send');
  var msgs    = doc.getElementById('nsi-chatbot-msgs');

  var history = [];
  var LLM_KEY = {llm_key_json};
  var LLM_URL = {llm_url_json};
  var LLM_UNREACHABLE = {unreachable_json};


  var SYS_HEAD = {sys_head_json};
  var CTX_BASE = {ctx_base_json};
  var CTX_FIELDS = {ctx_fields_json};
  var BLOCK_SCORING = {block_scoring_json};
  var BLOCK_WORKFLOW = {block_workflow_json};
  var SYS_TAIL = {sys_tail_json};
  var RE_SCORING = /score|grade|penal|deduct|formula|calcul|severity|stabilit|presence|pr.sence|\bwhy\b|pourquoi|compute|\bnote\b/i;
  var RE_WORKFLOW = /\bhow (do|can|to|should)|connect|credential|\buri\b|password|\bsteps?\b|install|\binputs?\b|utilis|\bcomment |connexion|mot de passe|identifiant|\bexport|download|t.l.charg/i;

  // Static parts first, so the model's prompt cache is reused between questions.
  function buildSys(text) {{
    var recent = text || '';
    var users = history.filter(function(m) {{ return m.role === 'user'; }}).slice(-2);
    users.forEach(function(m) {{ recent += ' ' + m.content; }});
    var lower = recent.toLowerCase();
    var out = SYS_HEAD + CTX_BASE;
    Object.keys(CTX_FIELDS).forEach(function(name) {{
      if (lower.indexOf(name.toLowerCase()) !== -1) {{ out += '\\n' + CTX_FIELDS[name]; }}
    }});
    if (RE_SCORING.test(recent)) {{ out += BLOCK_SCORING; }}
    if (RE_WORKFLOW.test(recent)) {{ out += BLOCK_WORKFLOW; }}
    return out + SYS_TAIL;
  }}

  // Process the long, fixed part of the prompt once in the background so the first
  // real question is not slowed down. Failures are ignored.
  fetch(LLM_URL, {{
    method: 'POST',
    headers: {{ 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + LLM_KEY }},
    body: JSON.stringify({{
      model: {llm_model_json},
      messages: [{{ role:'system', content:buildSys('') }}, {{ role:'user', content:'ok' }}],
      max_tokens: 1, temperature: 0
    }})
  }}).catch(function() {{}});

  function openChat() {{
    panel.classList.remove('nsi-hidden');
    toggle.style.display = 'none';
    input.focus();
  }}
  function closeChat() {{
    panel.classList.add('nsi-hidden');
    toggle.style.display = 'flex';
  }}

  var isExpanded = false;
  function toggleExpand() {{
    isExpanded = !isExpanded;
    if (isExpanded) {{
      panel.classList.add('nsi-expanded');
      resizeBtn.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="4 14 10 14 10 20"></polyline><polyline points="20 10 14 10 14 4"></polyline><line x1="14" y1="10" x2="21" y2="3"></line><line x1="3" y1="21" x2="10" y2="14"></line></svg>';
    }} else {{
      panel.classList.remove('nsi-expanded');
      resizeBtn.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 3 21 3 21 9"></polyline><polyline points="9 21 3 21 3 15"></polyline><line x1="21" y1="3" x2="14" y2="10"></line><line x1="3" y1="21" x2="10" y2="14"></line></svg>';
    }}
  }}

  toggle.addEventListener('click', openChat);
  closeBtn.addEventListener('click', closeChat);
  resizeBtn.addEventListener('click', toggleExpand);

  input.addEventListener('input', function() {{
    this.style.height = 'auto';
    this.style.height = Math.min(this.scrollHeight, 100) + 'px';
  }});
  input.addEventListener('keydown', function(e) {{
    if (e.key === 'Enter' && !e.shiftKey) {{ e.preventDefault(); send(); }}
  }});
  sendBtn.addEventListener('click', send);

  function addBubble(role, text) {{
    var b = doc.createElement('div');
    b.className = 'nsi-bubble ' + role;
    b.textContent = text;
    msgs.appendChild(b);
    msgs.scrollTop = msgs.scrollHeight;
  }}

  function showTyping() {{
    var t = doc.createElement('div');
    t.className = 'nsi-typing'; t.id = 'nsi-typing';
    t.innerHTML = '<span></span><span></span><span></span>';
    msgs.appendChild(t); msgs.scrollTop = msgs.scrollHeight;
  }}
  function hideTyping() {{
    var t = doc.getElementById('nsi-typing');
    if (t) t.remove();
  }}

  async function send() {{
    var text = input.value.trim();
    if (!text || sendBtn.disabled) return;
    input.value = ''; input.style.height = 'auto';
    sendBtn.disabled = true;

    addBubble('user', text);
    history.push({{ role:'user', content:text }});
    showTyping();

    try {{
      var payload = {{
        model: {llm_model_json},
        messages: [{{ role:'system', content:buildSys(text) }}, ...history.slice(-6)],
        max_tokens: 800,
        temperature: 0.2
      }};
      var res = await fetch(LLM_URL, {{
        method: 'POST',
        headers: {{
          'Content-Type': 'application/json',
          'Authorization': 'Bearer ' + LLM_KEY
        }},
        body: JSON.stringify(payload)
      }});
      if (!res.ok) {{
        var e = await res.json().catch(function() {{ return {{}}; }});
        throw new Error(e.error?.message || 'HTTP ' + res.status);
      }}
      var data = await res.json();
      var reply = data.choices[0].message.content;
      history.push({{ role:'assistant', content:reply }});
      hideTyping();
      addBubble('bot', reply);
    }} catch(err) {{
      hideTyping();
      if (err instanceof TypeError) {{
        addBubble('bot', LLM_UNREACHABLE);
      }} else {{
        addBubble('bot', '{texts["error_prefix"]}' + err.message);
      }}
    }}

    sendBtn.disabled = false;
    input.focus();
  }}

}})();
</script>
</body>
</html>"""

    # height=0 → invisible iframe; scrolling="no" to avoid layout artifacts
    components.html(html, height=0, scrolling=False)

