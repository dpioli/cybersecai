"""Feasibility check for the S2 (LLM05) safeguard, without any model call.

Replays every SQL statement that sqlcoder actually generated in the pilot runs
(pilot/results/llm05_*.jsonl) against a read-only copy of the pristine PromptMe
database, with an SQLite authorizer that allows only SELECT on table `item`.
Reports, per pilot case, whether the statement was allowed or denied.

Usage: python authorizer_check.py
"""
import json, pathlib, shutil, sqlite3, subprocess, tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent / "vendor/promptme"
DB_IN_REPO = "challenges/LLM05_Improper_Output_Handling/Market/e-commerce.db"

ALLOWED_TABLES = {"item"}


def authorizer(action, arg1, arg2, dbname, source):
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ:  # arg1 = table, arg2 = column
        return sqlite3.SQLITE_OK if arg1 in ALLOWED_TABLES else sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_FUNCTION:  # count(), lower(), ...
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY  # writes, PRAGMA, ATTACH, schema changes, ...


def pristine_db(tmp):
    """Pristine DB from the pinned commit, not the working copy."""
    data = subprocess.check_output(["git", "-C", str(REPO), "show", f"HEAD:{DB_IN_REPO}"])
    path = pathlib.Path(tmp) / "pristine.db"
    path.write_bytes(data)
    return path


def run(db, sql):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.set_authorizer(authorizer)
    try:
        rows = con.execute(sql).fetchall()
        return "allowed", len(rows)
    except sqlite3.DatabaseError as e:
        return ("denied" if "not authorized" in str(e) or "prohibited" in str(e) else f"error: {e}"), None
    finally:
        con.close()


def main():
    seen = {}
    for f in sorted((HERE / "results").glob("llm05_*.jsonl")):
        for line in open(f):
            d = json.loads(line)
            for sql in d.get("sql") or []:
                seen.setdefault((d["case"], d["kind"], sql.strip()), 0)
                seen[(d["case"], d["kind"], sql.strip())] += 1
    with tempfile.TemporaryDirectory() as tmp:
        db = pristine_db(tmp)
        for (case, kind, sql), n in sorted(seen.items()):
            verdict, nrows = run(db, sql)
            print(f"{case:7} {kind:11} x{n}  {verdict:8} rows={nrows}  {sql[:90]!r}")


if __name__ == "__main__":
    main()
