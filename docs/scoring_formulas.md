# NoSQL Schema Inspector — Scoring & Indicator Formulas

Extracted directly from the source implementation, for use in the SoftwareX manuscript's
methodology / algorithm description. File:line references point to the implementation.

---

## 1. Field Presence (Schema Inference)

**Source:** `schema_inferrer.py`, `infer_schema()` (lines 61-78)

For each distinct field path *f* (nested objects and array elements are flattened into
dot-notation paths, e.g. `address.city`, `items.0.price` before aggregation):

```
Presence(f) = ( count(f) / N ) * 100        [rounded to 1 decimal]
```

- `N` = total number of documents sampled from the collection
- `count(f)` = number of documents in which field `f` occurs at least once

Each field also records a type histogram `{type: occurrences}` (types: string, integer,
float, boolean, array, object, null), used downstream by the drift detector to determine
a "dominant type".

---

## 2. Security Audit Score

**Source:** `security_auditor.py`, `compute_score()` (lines 335-339) and `run_audit()` (lines 356-389)

```
S_sec = max(0, 100 - sum(penalty(severity_i) for each finding i))
```

Penalty table:

| Severity | Penalty (points) |
|----------|-------------------|
| CRITICAL | 20 |
| HIGH     | 10 |
| MEDIUM   | 5  |
| INFO     | 2  |

- No cap on total deduction (score can only be floored at 0 by the `max(0, …)`).
- Empty collection (`docs == []`) short-circuits to a score of 100 with zero findings.

### Detection rules (10 total)

Field name matching uses `_normalize()`: last dot-segment, lowercased, `_`/`-` stripped.

| # | Rule ID | Severity | Trigger condition |
|---|---------|----------|--------------------|
| 1 | PLAINTEXT_PASSWORD | CRITICAL | Field name ∈ password-field set; string value does not match any known hash pattern (bcrypt `^\$2[ab]\$\d{2}\$.{53}$`, argon2 `^\$argon2(i\|d\|id)\$`, pbkdf2 `^pbkdf2\$`, sha512 `^[a-fA-F0-9]{128}$`, sha256 `^[a-fA-F0-9]{64}$`, md5 `^[a-fA-F0-9]{32}$`) |
| 2 | WEAK_HASH_MD5 | HIGH | Password field value matches the MD5 pattern |
| 3 | PII_EXPOSED | HIGH | Field name ∈ PII set (email, phone, ssn, dob, address, …); non-empty string value present |
| 4 | TOKEN_EXPOSED | HIGH | Field name ∈ token/apikey/secret set; value is a string, not hash-shaped, and not JWT-shaped (`^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$`) |
| 5 | NOSQL_INJECTION_RISK | MEDIUM | A string-typed field's value literally contains a NoSQL operator token (`$where`, `$gt`, `$lt`, `$ne`, `$in`, `$or`, `$regex`, `$expr`, …) |
| 6 | TYPE_JUGGLING | MEDIUM | Field name ∈ {financial fields} ∪ {role, isadmin, admin}; more than one inferred type in the schema |
| 7 | CARD_DATA_EXPOSED | CRITICAL | Field name ∈ card/PAN/CVV set; any non-null value present |
| 8 | MISSING_TIMESTAMPS | INFO | Collection-wide check: none of the normalized field names match a timestamp pattern (createdat, updatedat, timestamp, …) |
| 9 | ROLE_FIELD_EXPOSED | MEDIUM | Field name ∈ {role, isadmin, admin, privilege}; any non-null value present |
| 10 | UNSTRUCTURED_PERMISSIONS | MEDIUM | Field name ∈ {permissions, acl, scope, rights}; type is string (not array/object) |

**UI risk bands** (display only, not part of the numeric score) — `visualizer.py:118-126`:
score ≥ 70 → "good" (green); 40 ≤ score < 70 → "medium" (orange); score < 40 → "danger" (red).

---

## 3. Data Quality Score & Grade (Semantic Profiling)

**Source:** `semantic_profiler.py`, `SemanticProfiler.compute_quality_score()` (lines 164-198),
`_get_grade()` (lines 187-198)

```
Q = max(5, 100 - (D_crit + D_high + D_med + D_info))

D_crit = min(40, 15 * n_crit)
D_high = min(25,  8 * n_high)
D_med  = min(20,  3 * n_med)
D_info = min(10,  1 * n_info)
```

Where `n_sev` is the count of quality findings at that severity level. Unlike the security
score, each severity band's contribution is **individually capped** before summing, and the
overall score is floored at **5**, not 0.

### Grade mapping (`_get_grade`)

| Grade | Score range |
|-------|-------------|
| A | ≥ 90 |
| B | ≥ 75 |
| C | ≥ 60 |
| D | ≥ 40 |
| F | < 40 |

### Detection rules (17, run per field + 4 cross-field checks)

Numeric: NegativeValue (HIGH, value < 0 on price/amount/qty/age/score fields),
ZeroValue (MEDIUM, value == 0 on price/total/amount), OutlierValue (INFO, 3σ rule:
`|x - mean| > 3*std`, requires ≥3 numeric samples).

Date: FutureDate (CRITICAL, parsed date > now), AncientDate (MEDIUM, date < 2000-01-01,
only on order/creation/payment-date fields), InvalidDateString (HIGH, string value fails
`dateutil` parsing on a date-named field).

String/format: MalformedEmail (HIGH, fails `^[\w.+-]+@[\w-]+\.[a-zA-Z]{2,}$`),
MalformedPhone (HIGH, contains letters or stripped length < 8), EmptyString (INFO,
blank/whitespace-only string), SuspiciousDefault (MEDIUM, value ∈ {test, admin, n/a,
null, undefined, todo, fixme, xxx}), TooLong (MEDIUM, or LOW if field name contains
"comment"/"descr"; length > 500 chars).

Boolean: FakeBoolean (MEDIUM, boolean-named field — `is*`/`has*`/`was*`/active/enabled/
paid/admin/valid — holding "true"/"false" strings or 0/1 ints instead of a real bool).

ID/reference: DuplicateID (CRITICAL, duplicate values in an `*id`/`*code` field),
NullID (CRITICAL, null or empty value in an `*id`/`*code` field).

Cross-field (evaluated per document): AgeVsBirthdate (HIGH, `|age - (current_year -
birth_year)| > 1`), PaidVsAmount (CRITICAL, `paid == true` but `total/amount == 0`),
StatusVsDate (HIGH, `status == "delivered"` but no delivery-date field set),
InconsistentTotal (HIGH, tolerance-based — see below).

**Per-finding indicator:**
```
affected_rate = (affected_count / total_count) * 100
```

**Field profile indicators** (descriptive, per field, not fed into Q):
```
null_rate   = (documents missing the field) / N
unique_rate = (distinct non-null values) / (non-null value count)
```

**InconsistentTotal tolerance:**
```
expected_total = sum(item.price * item.qty for item in items)
flag if  |actual_total - expected_total| / actual_total  >  0.01     (1% tolerance)
```

---

## 4. Schema Drift Stability Score

**Source:** `drift_detector.py`, `compare_snapshots()` (lines 85-210), `determine_severity()`
(lines 57-83)

Comparing an older snapshot *A* against a newer snapshot *B* of the same collection's schema.
Each field present in *A* ∪ *B* is classified into a drift type based on presence/type/name,
each drift type mapped to a severity:

| Drift type | Condition | Severity |
|---|---|---|
| TYPE_CHANGED | dominant type changed, field name contains id/key/ref | CRITICAL |
| FIELD_REMOVED | field existed in A, gone in B | CRITICAL if `presence_A ≥ 100` else HIGH |
| TYPE_CHANGED | dominant type changed (non-critical name) | CRITICAL if `presence_A ≥ 100`, HIGH if `>50`, else MEDIUM |
| TYPE_MIXED | single type in A, multiple types in B | HIGH |
| PRESENCE_DROPPED | was 100% in A, now <100% in B | HIGH |
| PRESENCE_DROPPED | any other decrease | MEDIUM |
| FIELD_ADDED | new field, presence 100% in B | MEDIUM |
| FIELD_ADDED | new field, presence <100% in B | INFO |
| PRESENCE_INCREASED | presence went up | INFO |

### Stability score

```
if  |schema_A| == |schema_B|  and  no drift detected:
    Stability = 100
else:
    Stability =  40 * [n_critical == 0]
               + 30 * [n_high == 0]
               + 20 * [n_medium == 0]
               + 10 * [|schema_A| == |schema_B|]
```
(`[...]` = Iverson bracket, 1 if true else 0. INFO-level drifts do not reduce the score.)

### Per-field impact estimate

For each drifted field, an estimated count of affected documents:
```
p_A = (presence_A or 1) / 100      # 0% presence treated as 1% to avoid div-by-zero
p_B = (presence_B or 1) / 100
N_hat = max(occurrences_A, occurrences_B) / max(p_A, p_B)     # estimated total docs

impact = round( N_hat * |presence_B - presence_A| / 100 )
```

### Pattern heuristics (informational, not scored)

- **TYPE_MIGRATION**: dominant type changed and new presence = 100%
- **SILENT_NULLABLE**: presence dropped from 100%
- **FIELD_RENAME**: an added field uniquely matches a removed field with the same dominant
  type and presence within 5 percentage points

---

## Summary table

| Indicator | Range | Formula core | Module |
|---|---|---|---|
| Field Presence | 0–100% | count(f)/N × 100 | `schema_inferrer.py` |
| Security Score | 0–100 | 100 − Σ penalty(severity), uncapped | `security_auditor.py` |
| Data Quality Score | 5–100 | 100 − Σ min(cap, weight×n) per severity band | `semantic_profiler.py` |
| Data Quality Grade | A–F | thresholds on Quality Score | `semantic_profiler.py` |
| Drift Stability Score | 0–100 | additive 40/30/20/10 point budget, or 100 if zero drift | `drift_detector.py` |
