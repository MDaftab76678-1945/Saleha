#!/usr/bin/env python3
"""SQL Whisper — real EXPLAIN QUERY PLAN against an in-process SQLite warehouse."""
import re
import sqlite3
import sys
import time

SCHEMA = """
CREATE TABLE orders (
  id INTEGER PRIMARY KEY, customer_id INTEGER, amount_cents INTEGER,
  status TEXT, created_at TEXT
);
CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, segment TEXT);
CREATE TABLE signups (id INTEGER PRIMARY KEY, day TEXT, channel TEXT);
CREATE TABLE events (id INTEGER PRIMARY KEY, name TEXT, user_id INTEGER);
CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_orders_created ON orders(created_at);
CREATE INDEX idx_signups_day ON signups(day);
"""

QUERIES = {
    "orders": (
        "SELECT c.name, COUNT(*) AS orders, SUM(o.amount_cents) AS cents "
        "FROM orders o JOIN customers c ON c.id = o.customer_id "
        "WHERE o.status = 'paid' GROUP BY c.name ORDER BY cents DESC LIMIT 10"
    ),
    "customers": "SELECT segment, COUNT(*) FROM customers GROUP BY segment",
    "signups": "SELECT day, COUNT(*) FROM signups GROUP BY day ORDER BY day",
    "events": "SELECT name, COUNT(*) FROM events GROUP BY name ORDER BY 2 DESC LIMIT 10",
}

GUARD_RE = re.compile(r"^\s*(SELECT|WITH|EXPLAIN|PRAGMA\s+table_info)", re.IGNORECASE)


def populate(conn):
    conn.executescript(SCHEMA)
    conn.executemany(
        "INSERT INTO orders VALUES (?,?,?,?,?)",
        [(i, i % 200, 1000 + (i * 37) % 90000, "paid" if i % 7 else "refunded",
          f"2026-{1 + (i % 9):02d}-{1 + (i % 28):02d}") for i in range(5000)],
    )
    conn.executemany(
        "INSERT INTO customers VALUES (?,?,?)",
        [(i, f"customer-{i}", ["smb", "mid", "ent"][i % 3]) for i in range(200)],
    )
    conn.executemany(
        "INSERT INTO signups (day, channel) VALUES (?,?)",
        [(f"2026-{1 + (i % 9):02d}-{1 + (i % 28):02d}", ["organic", "ads", "referral"][i % 3])
         for i in range(1200)],
    )
    conn.executemany(
        "INSERT INTO events VALUES (?,?,?)",
        [(i, ["login", "export", "invite", "upgrade"][i % 4], i % 300)
         for i in range(3000)],
    )
    conn.commit()


def pick_table(task):
    lowered = task.lower()
    for name in QUERIES:
        if name in lowered:
            return name
    return "orders"


def main():
    task = sys.stdin.read().strip()
    table = pick_table(task)
    sql = QUERIES[table]

    if not GUARD_RE.match(sql):
        print(f"Read-only guardrail REJECTED: {sql[:60]}", flush=True)
        sys.exit(0)

    conn = sqlite3.connect("/tmp/warehouse.db")
    populate(conn)

    print(f"SQL Whisper analysing query on '{table}' (5000-row warehouse)…", flush=True)
    started = time.perf_counter()
    plan_rows = conn.execute(f"EXPLAIN QUERY PLAN {sql}").fetchall()
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    plan = " | ".join(str(r[-1]) for r in plan_rows)
    print(f"Explained query plan in {elapsed_ms}ms · {plan}", flush=True)

    before = conn.total_changes
    rows = conn.execute(sql).fetchall()
    after = conn.total_changes
    writes = after - before
    print(
        f"Read-only guardrail held ({writes} writes) — statement classified as SELECT",
        flush=True,
    )

    bars = [r[1] if len(r) > 1 else r[0] for r in rows[:10]] or [0]
    peak = max(bars) or 1
    svg = ["<svg xmlns='http://www.w3.org/2000/svg' width='320' height='120'>"]
    for i, value in enumerate(bars):
        height = int(100 * value / peak)
        svg.append(f"<rect x='{10 + i * 30}' y='{110 - height}' width='24' "
                   f"height='{height}' fill='#7c5cff'/>")
    svg.append("</svg>")
    svg_text = "\n".join(svg)
    with open("/tmp/chart.svg", "w", encoding="utf-8") as fh:
        fh.write(svg_text)
    try:
        with open("/out/chart.svg", "w", encoding="utf-8") as fh:
            fh.write(svg_text)
        print("Artifact ready → /out/chart.svg", flush=True)
    except OSError:
        pass
    print(f"Chart saved to /tmp/chart.svg ({len(rows)} rows rendered)", flush=True)
    conn.close()


if __name__ == "__main__":
    main()
