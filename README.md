# Dayfolio Agent Bridge

**English** · [简体中文](README.zh-CN.md)

Schedule a Codex task by writing it in a calendar note. When it’s due, the bridge asks Codex to prepare a short answer and appends it to the same note.

**Dayfolio** is a Windows desktop calendar with a Markdown note attached to each event. **This repository** contains the open-source scheduler that connects those notes to the Codex CLI. The desktop app is maintained separately and its source is private. [Try the standalone demo](#try-the-demo) without installing Dayfolio.

## What can I do with it?

- **Before a meeting**, turn rough notes into an agenda and a list of decisions.
- **Before a user interview**, turn a product idea into questions you can ask.
- **Before a study session**, turn a passage you paste into the note into a short quiz.

For example, you have a 10:00 interview. In the event note, write:

```text
@codex 09:30

We're building a tool that helps parents print practice sheets.
Children have 15 minutes a day. Draft three questions about how
parents currently choose exercises.
```

At 09:30 local time, the task becomes eligible to run. When you open the event later, the original note is still there, followed by an answer like this:

> **Dayfolio Agent · 09:31**
>
> 1. Walk me through the last time you prepared a practice sheet.
> 2. When you only have 15 minutes, how do you decide which exercises to leave out?
> 3. How do you know when to bring a missed question back for another try?

The time is **when work can start**, not a delivery deadline. The bridge leaves unmarked events alone and never marks your event complete. It uses the text you provide. It does not browse the web, resume a chat, or execute instructions on your computer.

## Try the demo

**No Dayfolio account, calendar data, or background installation required.** The demo creates a local SQLite file with two fictional events. One is due now and the other has no AI instruction. The sample notes are in Chinese.

### 1. Preview without a model call

On Windows, install desktop Python 3.7 or newer (a supported release is recommended). Only the standard library is used. Clone the repository or download and extract the ZIP from **Code → Download ZIP**. Use PowerShell for the following commands.

```powershell
git clone https://github.com/nengquqiaoxiaoyun/dayfolio-agent-bridge.git
cd dayfolio-agent-bridge
```

If you used the ZIP, open PowerShell in the extracted folder and skip the two commands above. Then run:

```powershell
python -I -X utf8 bridge.py --demo .local/first
```

Expect one line like `09:30 due 102335530f`, followed by `preview`. The time and ID will vary. Use a new directory for each demo. If you already created this one, continue below.

### 2. Run one real task

You need a signed-in native Codex CLI. **This step sends the sample task to Codex and uses your account quota.** Run it on the same day you created the sample.

```powershell
codex login status
$db = '.local/first/calendar.sqlite3'
python -I bridge.py --db $db --run
python -I bridge.py --db $db --status
```

Look for `delivered`. Read both notes directly from the sample database:

```powershell
python -I -X utf8 -c "import sqlite3; db=sqlite3.connect('file:.local/first/calendar.sqlite3?mode=ro',uri=True); [print(title, notes, sep=chr(10)) for title,notes in db.execute('select title,notes from entries order by position')]"
```

Only the first note should have an answer. Run `python -I bridge.py --db $db --run` again and expect `idle`. The same request won’t be sent twice.

To try Windows Task Scheduler, run `.\install.ps1 -Demo -Enable`. It creates a separate sample and schedules one more real call about 20 seconds later.

## Connect your calendar

Automatic scheduling currently supports **Dayfolio desktop with SQLite schema v5**. Google Calendar, Outlook, shared feeds, and the web preview are unsupported. Back up your database first.

**Use only a calendar you control.** Anyone who can write to that database could trigger a model call. The event title, date, and entire note after the marker go to the Codex service. Do not include secrets or sensitive information. Avoid importing untrusted calendar entries.

With `python.exe` and `pythonw.exe` in the same installation directory and `codex.exe` on your PATH, run:

```powershell
# Preview today's candidates without sending anything
.\install.ps1

# Enable automatic runs for your Windows user
.\install.ps1 -Enable
```

The installer copies the runtime to `%LOCALAPPDATA%\Dayfolio-Agent-Bridge` and uses `%APPDATA%\app.dayfolio.desktop\calendar.sqlite3` by default. Use `-Database` or `-CodexPath` to specify other paths. Reinstall after updating this checkout or moving the CLI.

1. **Schedule.** Choose a date in Dayfolio. Put `@codex HH:MM` alone on the first line of the note, using a 24-hour clock. Start the task on the next line. Save and leave the editor. Existing requests are skipped on first installation.
2. **Wait.** The bridge checks at sign-in and every minute while the computer is awake and you are signed in. It waits 60 seconds after an edit and runs at most one task per check. A missed task can run later on its start date, never the next day.
3. **Read.** Return to the event to see the answer. Windows may also display a notification. A blank task, invalid time, note over 8,000 characters, or existing `## Dayfolio Agent · ` result heading prevents execution.
4. **Cancel or revise.** Remove the marker, delete the event, or mark it complete. A call already in progress may use quota, but its answer won’t overwrite a changed entry. To request another briefing, remove the previous result and change the instruction or time.

## Check, pause, or remove

```powershell
$n = 'Dayfolio-Agent-Bridge'
$db = "$env:APPDATA\app.dayfolio.desktop\calendar.sqlite3"
Get-ScheduledTaskInfo -TaskName $n
python -I bridge.py --db $db --status
Get-Content "$env:LOCALAPPDATA\Dayfolio-Agent-Bridge\bridge.log" -Tail 10
```

| What you see | What to do |
|---|---|
| `idle` or exit code 0 | Check the date, first line and note. A successful check can have no work. |
| `delivered` | Reopen the event or finish editing so Dayfolio can refresh. |
| `changed` | The note changed during execution. Review the latest version. |
| `ready` | An answer is cached. The next check can retry writing it without a second model call. |
| `failed` or `interrupted` | Check login, CLI compatibility and quota. Edit the instruction or time to retry after fixing the cause. |

The log appears after the first non-idle event. Pause with `Disable-ScheduledTask -TaskName $n` and resume with `Enable-ScheduledTask -TaskName $n`. To uninstall, disable the task, wait for it to finish, then run `Unregister-ScheduledTask -TaskName $n`. The optional demo task has a `-Demo` suffix. Removing tasks preserves local files and your notes.

## How it works

[bridge.py](bridge.py) locks the worker and tracks requests by event ID, date, title and note. [runner.py](runner.py) passes the task over stdin to an ephemeral, read-only Codex session with shell, apps, plugins and web search disabled. [calendar_store.py](calendar_store.py) rechecks the event before appending the answer and incrementing the calendar revision in one transaction.

The state directory beside the database (`.calendar.sqlite3.bridge` by default) can contain pending answers in plain text. Protect it and run only one scheduler per calendar. Check compatibility on a copy after Dayfolio upgrades.

Tested with Python 3.7.7 and codex-cli 0.180.0-alpha.5.1 on Windows. If flags differ, check `codex exec --help` and `codex features list`. Keep the sandbox enabled.

[Integration and recovery notes (中文)](docs/requirements.md) · [Feature map (中文)](docs/feature-map.md) · [MIT License](LICENSE)
