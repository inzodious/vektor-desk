import sqlite3
from datetime import date, timedelta

SAME = 5e-4
SEAM_DAYS = 120
LOOK_BACK_DAYS = 400


# ---- One footing for adjusted closes ----


def rescale(conn: sqlite3.Connection, table: str, symbol: str, before: str, by: float) -> None:
    conn.execute(f"UPDATE {table} SET adj_close = coalesce(adj_close, close) * ? WHERE symbol=? AND date < ?", (by, symbol, before))


def carry(conn: sqlite3.Connection, table: str, symbol: str, fresh: dict[str, float | None]) -> None:
    fresh = {d: v for d, v in fresh.items() if v}
    if not fresh:
        return
    q = f"SELECT date, coalesce(adj_close, close) FROM {table} WHERE symbol=? AND date BETWEEN ? AND ? ORDER BY date"
    rows = conn.execute(q, (symbol, min(fresh), max(fresh))).fetchall()
    for day, old in rows:
        if old and day in fresh:
            by = fresh[day] / old
            if abs(by - 1) > SAME:
                rescale(conn, table, symbol, day, by)
            return


# ---- Seams left by earlier top-ups ----


def _explained(off: float, ahead: list[float]) -> bool:
    for i in range(len(ahead)):
        known = 1.0
        for f in ahead[i:]:
            known *= f
            slack = SAME + 0.1 * min(1.0, abs(1 - known))
            if abs(known - 1) > slack and abs(off / known - 1) < slack:
                return True
    return False


def seams(rows: list[tuple]) -> list[tuple[str, float]]:
    out: list[tuple[str, float]] = []
    ahead: list[tuple[date, float]] = []
    for (_, c0, a0, _, _), (day, c1, a1, div, split) in zip(rows[-2::-1], rows[:0:-1], strict=True):
        step = (1 - div / c0) / split
        off = a1 / a0 / (c1 / c0) * step
        when = date.fromisoformat(day)
        if abs(off - 1) > SAME:
            reach = when + timedelta(days=SEAM_DAYS)
            if _explained(off, [f for ex, f in ahead if ex <= reach]):
                out.append((day, off))
        if step != 1:
            ahead.insert(0, (when, step))
    return out


def mend(conn: sqlite3.Connection, symbol: str) -> int:
    rows = conn.execute(
        """SELECT date, close, coalesce(adj_close, close), div_cash, split_factor FROM price_bars WHERE symbol=? AND close > 0
           AND date >= (SELECT date(max(date), ?) FROM price_bars WHERE symbol=?) ORDER BY date""",
        (symbol, f"-{LOOK_BACK_DAYS} days", symbol),
    ).fetchall()
    found = seams([tuple(r) for r in rows if r[2] and r[4] and r[3] < r[1]])
    for day, by in found:
        rescale(conn, "price_bars", symbol, day, by)
    return len(found)
