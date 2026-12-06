# Health assistant plant data

Drop files here; the backend re-reads them when they change
(or run `python -m app.scripts.load_health_plants` from `backend/`).

- `plants_*.json` (any number, e.g. `plants_1.json`, `plants_2.json`): a list of
  entries, upserted by `id`. Later files replace earlier entries with the same id.

  ```json
  {"id": "tulsi", "names": {"en": "Holy basil", "hi": "तुलसी", "kn": "ತುಳಸಿ"},
   "botanical": "Ocimum tenuiflorum", "parts": ["leaf"], "uses": ["cough", "cold"],
   "cited": "Author (year)", "name_clash_with": []}
  ```

- `health_safety_overrides.json`: a list (or `{"overrides": [...]}`) of
  `{"id", "risk", "pregnancy_caution", "caution_note", "emergency_only_uses", "endangered_wild"}`.
  `risk: "high"` means the plant is never suggested.

Entries without `cited` are shown with the source "plant table (source to be added)".
