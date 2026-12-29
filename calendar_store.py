"""Dayfolio v5 adapter. No migration or creation on an existing calendar."""
from datetime import datetime, timezone
import hashlib
import json
import re
import sqlite3
import uuid

HEADER = re.compile(r"@codex ([01]\d|2[0-3]):([0-5]\d)", re.ASCII)
MARKER = "## Dayfolio Agent · "
COLUMNS = "id, day, title, notes, completed, updated_at"


def create_demo(folder):
    folder.mkdir(parents=True, exist_ok=False)
    path = folder / "calendar.sqlite3"
    db = sqlite3.connect(str(path))
    try:
        db.executescript("""
            CREATE TABLE calendar_state(singleton INTEGER PRIMARY KEY, revision INTEGER NOT NULL);
            INSERT INTO calendar_state VALUES (1, 1);
            CREATE TABLE entries(id TEXT PRIMARY KEY, day TEXT NOT NULL, end_day TEXT,
                color_index INTEGER, title TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
                completed INTEGER DEFAULT 0, urgent INTEGER DEFAULT 0, updated_at TEXT,
                position INTEGER NOT NULL);
            PRAGMA user_version=5;
        """)
        now = datetime.now()
        for position, (title, notes) in enumerate([
            ("开源项目第一次讨论", now.strftime("@codex %H:%M") +
             "\n请为一个自动准备日程材料的开源项目，列出三个需要先讨论的问题，每条一句话。"),
            ("普通日程", "这条不应触发 AI"),
        ]):
            db.execute("INSERT INTO entries(id,day,title,notes,position) VALUES(?,?,?,?,?)",
                       (str(uuid.uuid4()), now.date().isoformat(), title, notes, position))
        db.commit()
    finally:
        db.close()
    return path


def connect(path, writable=False):
    mode = "rw" if writable else "ro"
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=" + mode, uri=True, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        if db.execute("PRAGMA user_version").fetchone()[0] != 5:
            raise ValueError("expected Dayfolio schema v5")
        if not db.execute("SELECT revision FROM calendar_state WHERE singleton=1").fetchone():
            raise ValueError("calendar revision missing")
        return db
    except Exception:
        db.close()
        raise


def key(row):
    # Changing a color or completing and reopening a task is not a new request
    data = json.dumps([row[name] for name in ("id", "day", "title", "notes")], ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def candidates(db):
    today = datetime.now().date().isoformat()
    rows = db.execute("SELECT " + COLUMNS + " FROM entries WHERE day=? AND completed=0 "
                      "AND substr(notes,1,7)='@codex ' ORDER BY position", (today,))
    for row in rows:
        header, _, body = row["notes"].partition("\n")
        match = HEADER.fullmatch(header.rstrip("\r"))
        if not match or not body.strip() or MARKER in body or len(row["notes"]) > 8000:
            continue
        yield header[7:12], row


def due(row, clock):
    now = datetime.now()
    return row["day"] == now.date().isoformat() and clock <= now.strftime("%H:%M")


def recently_edited(row):
    if not row["updated_at"]:
        return False
    try:
        stamp = datetime.fromisoformat(row["updated_at"].replace("Z", "+00:00"))
    except ValueError:
        return True
    return (datetime.now(timezone.utc) - stamp.astimezone(timezone.utc)).total_seconds() < 60


def current(db, row):
    fresh = db.execute("SELECT " + COLUMNS + " FROM entries WHERE id=?", (row["id"],)).fetchone()
    return fresh is not None and tuple(fresh) == tuple(row)


def deliver(db, row, answer):
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not current(db, row):
            return False
        now = datetime.now(timezone.utc)
        header = MARKER + now.astimezone().strftime("%Y-%m-%d %H:%M")
        # Keep generated Markdown, links and HTML inside a literal code block
        fence = max(["~~~"] + re.findall(r"~+", answer), key=len) + "~"
        text = "\n\n{}\n\n{}text\n{}\n{}".format(header, fence, answer, fence)
        db.execute("UPDATE entries SET notes=notes||?, updated_at=? WHERE id=?",
                   (text, now.isoformat(timespec="milliseconds").replace("+00:00", "Z"), row["id"]))
        if db.execute("UPDATE calendar_state SET revision=revision+1 WHERE singleton=1").rowcount != 1:
            raise ValueError("missing calendar revision")
        return True
