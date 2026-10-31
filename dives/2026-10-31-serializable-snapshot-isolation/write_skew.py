"""Write skew under snapshot isolation vs SSI in PostgreSQL.

Needs a scratch Postgres (any version >= 9.1) and psycopg2:
    DSN="host=127.0.0.1 port=5432 user=postgres" python3 write_skew.py
"""
import os
import psycopg2
from psycopg2 import errors

DSN = os.environ.get("DSN", "host=127.0.0.1 port=5432 user=postgres dbname=postgres")


def setup(n_doctors=2, index=True):
    c = psycopg2.connect(DSN); c.autocommit = True
    cur = c.cursor()
    cur.execute("DROP TABLE IF EXISTS doctors")
    cur.execute("CREATE TABLE doctors (id int PRIMARY KEY, name text, shift text, on_call bool)")
    rows = [(i, f"doc{i}", "night" if i <= 2 else f"day{i}", True) for i in range(1, n_doctors + 1)]
    cur.executemany("INSERT INTO doctors VALUES (%s,%s,%s,%s)", rows)
    if index:
        cur.execute("CREATE INDEX ON doctors (shift)")
    cur.execute("ANALYZE doctors")
    c.close()


def write_skew(level, seqscan=False):
    """Two sessions interleave: both read '2 on call', then each takes itself off."""
    a, b = psycopg2.connect(DSN), psycopg2.connect(DSN)
    for c in (a, b):
        c.set_session(isolation_level=level)
        if seqscan:  # force coarse relation-level SIREAD locks
            c.cursor().execute("SET enable_indexscan = off; SET enable_bitmapscan = off")
    ca, cb = a.cursor(), b.cursor()
    q = "SELECT count(*) FROM doctors WHERE shift = 'night' AND on_call"
    ca.execute(q); na = ca.fetchone()[0]
    cb.execute(q); nb = cb.fetchone()[0]
    out = [f"  A sees {na} on call, B sees {nb} on call"]
    if na >= 2:
        ca.execute("UPDATE doctors SET on_call = false WHERE id = 1")
    if nb >= 2:
        cb.execute("UPDATE doctors SET on_call = false WHERE id = 2")
    for name, c in (("A", a), ("B", b)):
        try:
            c.commit(); out.append(f"  {name} COMMIT ok")
        except errors.SerializationFailure as e:
            c.rollback(); out.append(f"  {name} COMMIT -> SQLSTATE {e.pgcode}: {e.pgerror.splitlines()[0]}")
    a.close(); b.close()
    chk = psycopg2.connect(DSN).cursor()
    chk.execute(q)
    out.append(f"  night doctors still on call: {chk.fetchone()[0]}")
    return "\n".join(out)


def false_positive(seqscan, sa="day3", sb="day4"):
    """Disjoint work: A reads+writes only shift sa, B only sb. Serial order exists either way."""
    a, b = psycopg2.connect(DSN), psycopg2.connect(DSN)
    for c in (a, b):
        c.set_session(isolation_level="SERIALIZABLE")
        if seqscan:
            c.cursor().execute("SET enable_indexscan = off; SET enable_bitmapscan = off")
    ca, cb = a.cursor(), b.cursor()
    ca.execute("SELECT count(*) FROM doctors WHERE shift = %s AND on_call", (sa,))
    cb.execute("SELECT count(*) FROM doctors WHERE shift = %s AND on_call", (sb,))
    ca.execute("SELECT mode, locktype, count(*) FROM pg_locks WHERE mode = 'SIReadLock' "
               "AND pid = pg_backend_pid() GROUP BY 1, 2 ORDER BY 2")
    locks = ca.fetchall()
    ca.execute("UPDATE doctors SET on_call = false WHERE shift = %s", (sa,))
    cb.execute("UPDATE doctors SET on_call = false WHERE shift = %s", (sb,))
    res = []
    for name, c in (("A", a), ("B", b)):
        try:
            c.commit(); res.append(f"{name} ok")
        except errors.SerializationFailure as e:
            c.rollback(); res.append(f"{name} 40001")
    a.close(); b.close()
    return f"  A's SIREAD locks: {locks}\n  outcome: {', '.join(res)}"


if __name__ == "__main__":
    setup(2)
    print("1) REPEATABLE READ (= snapshot isolation in PostgreSQL)")
    print(write_skew("REPEATABLE READ"))
    setup(2)
    print("2) SERIALIZABLE (= SSI)")
    print(write_skew("SERIALIZABLE"))
    setup(2000)
    print("3) SERIALIZABLE, disjoint rows far apart in the index (day3 vs day1500)")
    print(false_positive(False, "day3", "day1500"))
    setup(2000)
    print("4) SERIALIZABLE, disjoint rows on the same index leaf page (day3 vs day4)")
    print(false_positive(False, "day3", "day4"))
    setup(2000)
    print("5) SERIALIZABLE, disjoint rows far apart, forced seq scan (relation SIREAD lock)")
    print(false_positive(True, "day3", "day1500"))
