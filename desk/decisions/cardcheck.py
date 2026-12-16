import json
from datetime import date

from desk.decisions.store import has_mirror

PREF = "bank"
CENT = 1.0


# ---- Which checkpoints ----


def _day(value) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def is_card(c: dict) -> bool:
    words = " ".join(str(c.get(f) or "") for f in ("key", "name", "source")).lower()
    return "card" in words


# ---- Reading the card from the mirror ----


def _prefs(conn) -> list[tuple[dict, str | None]]:
    if not has_mirror(conn):
        return []
    try:
        rows = conn.execute(
            "SELECT json, at FROM mirror.row_history WHERE tbl='prefs' AND op='upsert' UNION ALL SELECT json, at FROM mirror.rows WHERE tbl='prefs'"
        ).fetchall()
    except Exception:  # noqa: BLE001
        return []
    out = []
    for r in rows:
        try:
            pref = json.loads(r["json"])
        except (TypeError, ValueError):
            continue
        if isinstance(pref, dict) and pref.get("key") == PREF and isinstance(pref.get("value"), dict):
            out.append((pref["value"], r["at"]))
    return out


def _num(value) -> float | None:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def readings(conn) -> dict[str, list[dict]]:
    cards: dict[str, list[dict]] = {}
    for bank, at in _prefs(conn):
        mapping = bank.get("mapping") if isinstance(bank.get("mapping"), dict) else {}
        for a in bank.get("accounts") or ():
            if not isinstance(a, dict) or not a.get("id"):
                continue
            debt = a.get("debt") if isinstance(a.get("debt"), dict) else {}
            role = mapping.get(a["id"])
            if role == "ignore" or not (role == "card" or debt.get("kind") == "card"):
                continue
            cards.setdefault(str(a["id"]), []).append(
                {
                    "due": _day(debt.get("dueDate")),
                    "statement_on": _day(debt.get("statementDate")),
                    "statement": _num(debt.get("statementBalance")),
                    "paid": _num(debt.get("lastPaid")),
                    "paid_on": _day(debt.get("lastPaidOn")),
                    "overdue": debt.get("overdue") is True,
                    "balance": _num(a.get("balance")),
                    "balance_on": _day(a.get("balanceDate")) or _day(at),
                }
            )
    return cards


def _card(reads: list[dict], month: str) -> tuple[bool | None, float, float] | None:
    cycle = [r for r in reads if r["due"] and r["due"].isoformat()[:7] == month]
    if not cycle:
        return None
    due = max(r["due"] for r in cycle)
    owed = max((r["statement"] for r in cycle if r["statement"] is not None), default=None)
    opened = max((r["statement_on"] for r in cycle if r["statement_on"]), default=None)
    if owed is None:
        return None
    if owed <= CENT:
        return True, owed, owed
    if any(r["overdue"] and r["due"] == due for r in reads):
        return False, owed, 0.0
    after = [r for r in reads if r["paid_on"] and r["paid"] and (opened is None or r["paid_on"] >= opened) and r["paid_on"] <= due]
    paid = sum(p for _, p in {(r["paid_on"], r["paid"]) for r in after})
    zero = any(
        r["balance"] is not None and abs(r["balance"]) <= CENT and r["balance_on"] and (opened is None or r["balance_on"] >= opened) and r["balance_on"] <= due
        for r in reads
    )
    if zero or paid >= owed - CENT:
        return True, owed, owed if zero else paid
    return None, owed, paid


def judge(conn, month: str) -> dict | None:
    found = [got for reads in readings(conn).values() if (got := _card(reads, month))]
    if not found:
        return None
    if any(v is False for v, _, _ in found):
        return {"passed": False, "value": "A card shows past due"}
    if all(v is True for v, _, _ in found):
        return {"passed": True, "value": "Paid in full" if len(found) == 1 else f"{len(found)} cards paid in full"}
    owed, paid = sum(o for _, o, _ in found), sum(p for _, _, p in found)
    return {"passed": None, "value": f"Paid ${paid:,.0f} of ${owed:,.0f} so far"}
