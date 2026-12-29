"""Calendar adapters share a small, explicit contract with the scheduler."""
from abc import ABC, abstractmethod
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

import calendar_store

HEADER = re.compile(r"@codex ([01]\d|2[0-3]):([0-5]\d)", re.ASCII)
MARKER = "## Calendar Agent · "


LABELS = dict(waiting="⏳ 等待执行", queued="📬 已投递", running="🟢 执行中",
              failed="❌ 执行失败", delivered="✅ 已完成", uncertain="⚠️ 待核对")


def split_title(title):
    for status, label in LABELS.items():
        prefix = label + " · "
        if title.startswith(prefix):
            return status, title[len(prefix):]
    return None, title


def labeled(row, status):
    return LABELS[status] + " · " + row["title"]


def parse(notes):
    header, _, body = notes.partition("\n")
    if (not HEADER.fullmatch(header.rstrip("\r")) or not body.strip() or
            len(notes) > 8000 or MARKER in body or calendar_store.MARKER in body):
        return None
    return header[7:12]


def key(row):
    # Preserve identities from the original SQLite scheduler
    data = json.dumps([row[name] for name in ("id", "day", "title", "notes")], ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def recently_edited(row):
    if not row["updated_at"]:
        return False
    try:
        stamp = datetime.fromisoformat(row["updated_at"].replace("Z", "+00:00"))
    except ValueError:
        return True
    return (datetime.now(timezone.utc) - stamp.astimezone(timezone.utc)).total_seconds() < 60


class CalendarProvider(ABC):
    def today(self):
        return datetime.now().date().isoformat()

    def due(self, row, clock):
        now = datetime.now()
        return row["day"] == now.date().isoformat() and clock <= now.strftime("%H:%M")

    @abstractmethod
    def candidates(self, baseline=False):
        """Yield (HH:MM, row) with id, day, title, notes and updated_at."""

    @abstractmethod
    def current(self, row):
        """Confirm the task is unchanged just before spending quota."""

    @abstractmethod
    def deliver(self, row, answer):
        """Return False for stale work. Raise on a retryable write failure."""

    def close(self):
        pass


class SQLiteCalendar(CalendarProvider):
    def __init__(self, path, writable):
        self.db = calendar_store.connect(path, writable)

    def close(self):
        self.db.close()

    @staticmethod
    def entry(raw):
        label, title = split_title(raw["title"])
        return dict(dict(raw), label=label, title=title, snapshot=raw)

    def candidates(self, baseline=False):
        statement = ("SELECT " + calendar_store.COLUMNS +
                     " FROM entries WHERE substr(notes,1,7)='@codex '")
        if baseline:
            for row in self.db.execute(statement):
                yield "", self.entry(row)
            return
        statement += " AND day=? AND completed=0 ORDER BY position"
        for row in self.db.execute(statement, (self.today(),)):
            clock = parse(row["notes"])
            if clock:
                yield clock, self.entry(row)

    def current(self, row):
        return calendar_store.current(self.db, row["snapshot"])

    def progress(self, row, status):
        if row["label"] == status:
            return True
        fresh = calendar_store.update(self.db, row["snapshot"], labeled(row, status))
        if not fresh:
            return False
        row.update(self.entry(fresh))
        return True

    def deliver(self, row, answer):
        title = labeled(row, "delivered") if row["label"] else row["title"]
        return bool(calendar_store.update(self.db, row["snapshot"], title, answer))


class FolderCalendar(CalendarProvider):
    """A folder of dated Markdown notes; answers never replace source files."""
    def __init__(self, path):
        if not path.is_dir():
            raise ValueError("expected an existing notes directory")
        self.path = path

    def read(self, path):
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 32003:
            return None
        try:
            notes = path.read_text(encoding="utf-8-sig")
        except (FileNotFoundError, UnicodeError):
            return None
        stamp = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        return dict(id=path.name, day=path.name[:10], title=path.stem[11:], notes=notes,
                    updated_at=stamp.isoformat())

    def candidates(self, baseline=False):
        pattern = "????-??-?? *.md" if baseline else self.today() + " *.md"
        for path in sorted(self.path.glob(pattern)):
            row = self.read(path)
            if row and row["title"].strip():
                clock = parse(row["notes"])
                if clock:
                    yield clock, row

    def current(self, row):
        return self.read(self.path / row["id"]) == row

    def deliver(self, row, answer):
        root = self.path / "answers"
        if root.is_symlink():
            raise ValueError("refusing linked answers directory")
        root.mkdir(exist_ok=True)
        name = Path(row["id"]).stem + "-" + key(row)[:12] + ".txt"
        with tempfile.NamedTemporaryFile(dir=str(root), delete=False, mode="w", encoding="utf-8") as tmp:
            tmp.write(answer + "\n")
        try:
            if not self.current(row):
                return False
            os.replace(tmp.name, str(root / name))
            return True
        finally:
            if os.path.exists(tmp.name):
                os.unlink(tmp.name)
