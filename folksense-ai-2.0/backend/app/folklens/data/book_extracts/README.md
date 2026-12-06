# Book Extracts (`data/book_extracts/`)

Place one markdown (`.md`) file per extract from:

> de Braganca Pereira, A. B. (1940; transl. M. A. Couto, 2008). *Ethnography of Goa, Daman and Diu*. Penguin.

## Required Front Matter

```markdown
---
page: 123
section: Folk Medicine
entry_type: remedy
plant_or_material: Example plant
part: Leaf
use_category: Fever
---
Short paraphrase of at most two sentences without any dosing, preparation, or application steps.
```

- `entry_type` must be `remedy` or `indicator`.
- Do **not** include dosing, preparation, or application steps; `ingest_book.py` will strip them and log a warning.
- Optional remedy fields: `method_description` — a paraphrase of at most two sentences of what the source says about the method, written by the archivist from the printed page and never generated; it is stripped (with a warning) if it contains a digit, a unit or quantity, or cure/treat/relieves wording. `method_checked` — `true` only once the archivist has checked that description against the printed page (default `false`). The method line on a card requires both plus a non-`TODO` page and no safety, name, or serious-condition flags.
- All book-only entries are assigned `source_type = historical_ethnography` and `evidence_label = not_yet_tested`.

Run ingestion with:

```powershell
.\.venv\Scripts\python.exe ingest_book.py
```
