"""Calendar Agent scheduler. Run once per minute; no server or inbound port."""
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
from calendar_store import create_demo
from providers import FolderCalendar, SQLiteCalendar, key, recently_edited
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


def process(source, state, args, agent):
    # An interrupted call might have consumed quota; do not silently repeat it
    with state:
        state.execute("UPDATE runs SET status='interrupted' WHERE status='running'")
    if args.baseline:
        with state:
            state.executemany("INSERT OR IGNORE INTO runs VALUES(?, 'skipped', datetime('now'), NULL)",
                              ((key(row),) for _, row in source.candidates(baseline=True)))
        return "initialized"

    tasks = sorted(source.candidates(), key=lambda item: item[0])
    for clock, row in tasks:
        if not source.due(row, clock):
            continue
        if args.background and recently_edited(row):
            continue
        job = key(row)
        prior = state.execute("SELECT status, answer FROM runs WHERE job=?", (job,)).fetchone()
        if prior and prior[0] != "ready":
            continue
        if not source.current(row):
            continue
        if prior:
            answer = prior[1]
        else:
            record(state, job, "running")
            prompt = json.dumps({"date": row["day"], "title": row["title"],
                                 "task": row["notes"].partition("\n")[2]}, ensure_ascii=False)
            try:
                answer = agent(prompt, args.timeout, args.codex)
            except (OSError, RuntimeError, subprocess.TimeoutExpired, UnicodeError) as error:
                record(state, job, "failed")
                raise RuntimeError(str(error) if isinstance(error, RuntimeError)
                                   else type(error).__name__) from error
            record(state, job, "ready", answer)
        # A transient database lock leaves 'ready' for the next tick, without another model call
        status = "delivered" if source.deliver(row, answer) else "changed"
        record(state, job, status)
        return status
    return "idle"


def google_source(path, args):
    try:
        from google_calendar import GoogleCalendar, authorize
        if args.setup:
            return authorize(path, args.setup, args.timezone)
        return GoogleCalendar(path)
    except (ImportError, SyntaxError) as error:
        raise RuntimeError("Google requires Python 3.10+ and requirements-google.txt") from error
    except RuntimeError:
        raise
    except Exception as error:
        raise RuntimeError("Google setup or credentials unavailable: " + type(error).__name__) from error


def execute(path, args):
    if args.google:
        folder = path
    elif args.folder:
        folder = path / ".calendar-agent"
    else:
        folder = path.parent / ("." + path.name + ".bridge")
    if args.status:
        if not (folder / "runs.sqlite3").exists():
            return "no runs yet"
        with closing(sqlite3.connect((folder / "runs.sqlite3").as_uri() + "?mode=ro", uri=True)) as state:
            for row in state.execute("SELECT updated, status, substr(job,1,10) FROM runs "
                                     "ORDER BY updated DESC LIMIT 20"):
                print(*row)
        return "status"
    if args.setup:
        with exclusive(folder) as acquired:
            if not acquired:
                raise RuntimeError("profile busy")
            return google_source(path, args)
    if args.google:
        source = google_source(path, args)
    elif args.folder:
        source = FolderCalendar(path)
    else:
        source = SQLiteCalendar(path, args.run)
    with closing(source):
        if not args.run and not args.baseline:
            for clock, row in source.candidates():
                print(clock, "due" if source.due(row, clock) else "scheduled", key(row)[:10])
            return "preview"
        with exclusive(folder) as acquired:
            if not acquired:
                if args.baseline:
                    raise RuntimeError("worker busy")
                return "busy"
            with closing(sqlite3.connect(str(folder / "runs.sqlite3"))) as state:
                state.execute("CREATE TABLE IF NOT EXISTS runs(job TEXT PRIMARY KEY, status TEXT, "
                              "updated TEXT, answer TEXT)")
                return process(source, state, args, prepare)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--folder", type=Path, help="directory of YYYY-MM-DD Title.md notes")
    target.add_argument("--google", type=Path, help="private Google profile directory")
    target.add_argument("--db", type=Path, help="existing Dayfolio v5 file")
    target.add_argument("--demo", type=Path, help="create a new isolated calendar in a NEW folder")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--setup", type=Path, help="authorize or reconnect a Google profile with desktop OAuth JSON")
    parser.add_argument("--timezone", default="UTC", help="IANA zone for a new Google calendar")
    mode.add_argument("--run", action="store_true", help="execute at most one due task")
    mode.add_argument("--baseline", action="store_true", help="skip existing marked entries")
    mode.add_argument("--status", action="store_true", help="recent outcomes, without notes")
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--codex", help="absolute path to the Codex CLI executable")
    parser.add_argument("--background", action="store_true", help="Windows notifications and log")
    args = parser.parse_args()
    if args.setup and not args.google:
        parser.error("--setup requires --google")
    if not 1 <= args.timeout <= 240:
        parser.error("timeout must be 1..240 seconds")
    try:
        path = create_demo(args.demo) if args.demo else (args.folder or args.google or args.db).resolve()
        result = execute(path, args)
        code = 0
    except Exception as error:
        result = "error " + (str(error) if type(error) in (RuntimeError, ValueError)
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
