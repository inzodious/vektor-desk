import json

from desk.decisions.store import has_mirror

PREF = "flightMarks"
CHECKPOINT = "cp:"
DONE = ("done", "passed", "met", "yes", "true", "complete", "completed")
PASS = ("pass", "passed_on", "skipped", "skip")
MISSED = ("missed", "not_met", "failed", "no", "false")
REASON = "Ticked in Escape Vektor."


def _word(entry) -> str | None:
    if isinstance(entry, bool):
        return "done" if entry else None
    if isinstance(entry, str):
        return entry.strip().lower() or None
    if isinstance(entry, dict):
        for field in ("state", "status"):
            if isinstance(entry.get(field), str):
                return entry[field].strip().lower() or None
        if isinstance(entry.get("done"), bool):
            return "done" if entry["done"] else None
    return None


def _when(entry, fallback: str | None) -> str | None:
    if isinstance(entry, dict):
        for field in ("at", "on", "when"):
            if isinstance(entry.get(field), str):
                return entry[field]
    return fallback


def marks(conn) -> dict:
    out = {"steps": {}, "checkpoints": {}}
    if not has_mirror(conn):
        return out
    try:
        rows = conn.execute("SELECT json, at FROM mirror.rows WHERE tbl='prefs'").fetchall()
    except Exception:  # noqa: BLE001
        return out
    for r in rows:
        try:
            pref = json.loads(r["json"])
        except (TypeError, ValueError):
            continue
        if not isinstance(pref, dict) or pref.get("key") != PREF or not isinstance(pref.get("value"), dict):
            continue
        for key, entry in pref["value"].items():
            word = _word(entry)
            if not word or not isinstance(key, str):
                continue
            at = _when(entry, r["at"])
            if key.startswith(CHECKPOINT):
                state = "passed" if word in DONE else "missed" if word in MISSED + PASS else None
                if state:
                    out["checkpoints"][key[len(CHECKPOINT) :]] = {"state": state, "at": at}
            else:
                state = "done" if word in DONE else "passed" if word in PASS + MISSED else None
                if state:
                    out["steps"][key] = {"state": state, "at": at}
    return out
