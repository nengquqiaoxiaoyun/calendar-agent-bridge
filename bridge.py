"""Local Dayfolio scheduler. Run once per minute; no server or inbound port."""
import argparse
from contextlib import closing, contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import calendar_store as calendar
from runner import prepare


@contextmanager
def exclusive(folder):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "worker.lock").open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True


def record(state, job, status, answer=None):
    with state:
        state.execute("INSERT OR REPLACE INTO runs VALUES(?,?,?,?)",
                      (job, status, datetime.now().isoformat(timespec="seconds"), answer))


def process(db, state, args):
    # An interrupted call might have consumed quota; do not silently repeat it
    with state:
        state.execute("UPDATE runs SET status='interrupted' WHERE status='running'")
    if args.baseline:
        rows = db.execute("SELECT " + calendar.COLUMNS +
                          " FROM entries WHERE substr(notes,1,7)='@codex '")
        with state:
            state.executemany("INSERT OR IGNORE INTO runs VALUES(?, 'skipped', datetime('now'), NULL)",
                              ((calendar.key(row),) for row in rows))
        return "initialized"

    tasks = sorted(calendar.candidates(db), key=lambda item: item[0])
    for clock, row in tasks:
        if not calendar.due(row, clock):
            continue
        if args.background and calendar.recently_edited(row):
            continue
        job = calendar.key(row)
        prior = state.execute("SELECT status, answer FROM runs WHERE job=?", (job,)).fetchone()
        if prior and prior[0] != "ready":
            continue
        if not calendar.current(db, row):
            continue
        if prior:
            answer = prior[1]
        else:
            record(state, job, "running")
            prompt = json.dumps({"date": row["day"], "title": row["title"],
                                 "task": row["notes"].partition("\n")[2]}, ensure_ascii=False)
            try:
                answer = prepare(prompt, args.timeout, args.codex)
            except (OSError, RuntimeError, subprocess.TimeoutExpired, UnicodeError) as error:
                record(state, job, "failed")
                raise RuntimeError(str(error) if isinstance(error, RuntimeError)
                                   else type(error).__name__) from error
            record(state, job, "ready", answer)
        # A transient database lock leaves 'ready' for the next tick, without another model call
        status = "delivered" if calendar.deliver(db, row, answer) else "changed"
        record(state, job, status)
        return status
    return "idle"


def execute(path, args):
    folder = path.parent / ("." + path.name + ".bridge")
    if args.status:
        with closing(sqlite3.connect((folder / "runs.sqlite3").as_uri() + "?mode=ro", uri=True)) as state:
            for row in state.execute("SELECT updated, status, substr(job,1,10) FROM runs "
                                     "ORDER BY updated DESC LIMIT 20"):
                print(*row)
        return "status"
    with closing(calendar.connect(path, writable=args.run)) as db:
        if not args.run and not args.baseline:
            for clock, row in calendar.candidates(db):
                print(clock, "due" if calendar.due(row, clock) else "scheduled", calendar.key(row)[:10])
            return "preview"
        with exclusive(folder) as acquired:
            if not acquired:
                if args.baseline:
                    raise RuntimeError("worker busy")
                return "busy"
            with closing(sqlite3.connect(str(folder / "runs.sqlite3"))) as state:
                state.execute("CREATE TABLE IF NOT EXISTS runs(job TEXT PRIMARY KEY, status TEXT, "
                              "updated TEXT, answer TEXT)")
                return process(db, state, args)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--db", type=Path, help="existing Dayfolio v5 file")
    target.add_argument("--demo", type=Path, help="create a new isolated calendar in a NEW folder")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--run", action="store_true", help="execute at most one due task")
    mode.add_argument("--baseline", action="store_true", help="skip existing marked entries")
    mode.add_argument("--status", action="store_true", help="recent outcomes, without notes")
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--codex", help="absolute path to the Codex CLI executable")
    parser.add_argument("--background", action="store_true", help="Windows notifications and log")
    args = parser.parse_args()
    if not 1 <= args.timeout <= 240:
        parser.error("timeout must be 1..240 seconds")
    try:
        path = calendar.create_demo(args.demo) if args.demo else args.db.resolve()
        result = execute(path, args)
        code = 0
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
        result = "error " + (str(error) if isinstance(error, (RuntimeError, ValueError))
                             else type(error).__name__)
        code = 1
    if not args.background:
        print(result)
    elif result not in ("busy", "idle"):
        log = Path(__file__).with_name("bridge.log")
        if log.exists() and log.stat().st_size > 512000:
            log.replace(log.with_suffix(".old"))
        with log.open("a", encoding="utf-8") as stream:
            stream.write(datetime.now().isoformat(timespec="seconds") + " " + result + "\n")
        if os.name == "nt":
            ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
            try:
                subprocess.run([str(ps), "-NoProfile", "-NonInteractive", "-File",
                                str(Path(__file__).with_name("notify.ps1")), result.split()[0]],
                               creationflags=subprocess.CREATE_NO_WINDOW, timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                pass
    return code


if __name__ == "__main__":
    raise SystemExit(main())
