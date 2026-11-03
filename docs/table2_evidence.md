# Evidence behind Table 2 (manuscript)

Table 2 of the NoSQLInspector paper compares the tool with representative commercial and academic tools.
This file lists, for every entry that is **Partial** (or that a reader may contest), the public
documentation it is based on, so that each cell can be checked.

## Criteria

| Symbol | Meaning |
|---|---|
| ✓ | Supported as a documented feature |
| Partial | Available only in a restricted form: (a) it requires manual steps, scripting or a plug-in; (b) it covers only part of the task, for example documentation export without inspection findings, or comparison of two schemas without a stored history; or (c) it is limited to some data models or file formats |
| – | Not supported or not documented |

The same criteria are applied to NoSQLInspector itself.

## Partial entries

| Tool | Feature | Criterion | Evidence (page) | Checked |
|---|---|---|---|---|
| Hackolade | Automated reporting | (b) documentation of the data model (HTML, Markdown, PDF), no inspection findings or scores | https://hackolade.com/help/Generatedocumentation.html (HTML and Markdown in Pro editions, PDF in all editions) | 2026-11-03 (search result); [..] page read |
| DbSchema | Automated reporting | (b) HTML5, PDF and Markdown schema documentation, no inspection findings | https://dbschema.com/documentation/schema-documentation.html (Pro feature) | 2026-11-03 (search result); [..] page read |
| Studio 3T | Automated reporting | (b) Schema Explorer report exported to Word or CSV, no security or quality findings | https://studio3t.com/knowledge-base/articles/schema-explorer/ ("Generate documentation") | 2026-11-03 (search result); [..] page read |
| Studio 3T | Reverse engineering | [..] I found no documented generation of a data model from an existing database; Schema Explorer analyses fields and types. Keep Partial only if you have a page that supports it; otherwise change the cell to "–" | [..] | [..] |
| DbSchema | Query development | [..] | [..] | [..] |
| DbSchema | Schema evolution monitoring | (b) comparison of two schemas, no stored history | [..] (DbSchema schema synchronization / compare page) | [..] |
| NoSQL Vis | Schema visualization | (c) / (b) [..] | its SoftwareX article (SoftwareX 35:102778): read-only exploration over bounded previews | [..] |
| NoSQL Vis | Automated reporting | [..] | its SoftwareX article | [..] |
| MongoFlow | Automated reporting | [..] | its SoftwareX article (SoftwareX 35:102906) | [..] |
| NoSQLInspector | Query development | (b) and (c) the interface generates ready-to-use MongoDB shell commands (find, aggregate, updateMany) to investigate or fix each data-quality finding; there is no query editor, no query execution and no equivalent for CouchDB or Firestore | `app.py` (generated `db.<collection>.find / aggregate / updateMany` commands in the Data Quality tab) | n/a |

## Other entries to keep documented

| Tool | Feature | Value | Evidence |
|---|---|---|---|
| MongoDB Compass | Schema discovery | ✓ (analysis of a sample of documents) | https://www.mongodb.com/docs/compass/master/schema/ . The sample size (1,000 documents) is reported by secondary sources only; do not state it in the paper unless the official page does. |
| NoSQL Vis | Schema discovery, AI-assisted support | – | described by its authors as future work (SoftwareX 35:102778) |

## How to update

For each row marked `[..]`, open the page, check the claim, note the URL and the date in the last two
columns, and change the cell of Table 2 if the claim does not hold. The "accessed" date of the Table 2 legend
must be the latest date in the "Checked" column.
