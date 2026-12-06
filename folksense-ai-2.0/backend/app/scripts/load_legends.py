"""Check and load farmer legend files.

    python -m app.scripts.load_legends          (run from backend/)

Reads every backend/data/farmer_legends_*.json, adds empty name_hi, name_kn,
meaning_hi and meaning_kn fields where missing (nothing else in the files is
changed), builds the chatbot catalogue exactly as the backend does on start-up,
and prints what was loaded, any problems, and which entries still need Hindi
and Kannada text. Restart the backend afterwards so the running server uses
the new files.
"""

from __future__ import annotations

from app.services import legends


def main() -> None:
    changed = legends.add_language_fields()
    if changed:
        print("Added empty language fields to:", ", ".join(changed))

    entries, _ = legends.load_files()
    from app.services import folk_signs  # builds the catalogue (same as start-up)

    warnings = folk_signs.reload_catalogue()
    files: dict[str, int] = {}
    for e in entries.values():
        files[e["file"]] = files.get(e["file"], 0) + 1
    print(f"Legend files: {len(files)}")
    for name, n in sorted(files.items()):
        print(f"  {name}: {n} entries")
    print(f"Legends loaded: {len(entries)}; catalogue size: {len(folk_signs.CATALOGUE)}")
    for e in entries.values():
        s = folk_signs.SIGN_BY_CODE.get(e["id"], {})
        extra = []
        if s.get("related_ids"):
            extra.append("related: " + ", ".join(s["related_ids"]))
        if s.get("conflict_note"):
            extra.append("CONFLICT")
        print(f"  - {e['id']} [{e['time_scale']}, {e.get('category', '')}]" + (f"  ({'; '.join(extra)})" if extra else ""))
    if warnings:
        print("Warnings:")
        for w in warnings:
            print("  !", w)
    todo = legends.needs_translation(entries)
    print(f"\nNeed Hindi/Kannada text ({len(todo)} entries):")
    for t in todo:
        print(f"  {t['file']}  {t['id']}: {', '.join(t['missing'])}")


if __name__ == "__main__":
    main()
