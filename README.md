# Calendar Agent Bridge

English · [简体中文](README.zh-CN.md)

**Put a task on your calendar and come back to a draft.** For a 10 AM interview, create a Google Calendar event in **AI Tasks** and put this in the description.

~~~text
@codex 09:30
We're interviewing teachers about paper worksheets.
Draft five open questions and one follow-up for each.
~~~

At 9:30 your Windows PC can send the date, title and instructions to the signed-in Codex CLI. The answer appears below the original description. You can also use it for checklists, agendas and study prompts. Supply the context in the note. The default CLI runner disables web search, shell and connected apps. To follow progress in one conversation, see [Codex Desktop](#follow-tasks-in-codex-desktop-optional).

| Source | How to schedule | Where to find the answer |
| --- | --- | --- |
| Google Calendar | First line `@codex` for event start or `@codex HH:MM` for a specific time that day | Original event in the dedicated calendar |
| Markdown | `YYYY-MM-DD Title.md` with `@codex HH:MM` on line one | Separate file under `answers/` |
| Existing SQLite integration | [Supported schema and commands](docs/requirements.md) | Original note |

## Try it without a calendar account

Use PowerShell with Git, Python 3.13 and a recent [Codex CLI](https://developers.openai.com/codex/cli/) on PATH. Sign in with `codex login` first. The preview lists candidates without calling Codex. The command with `--run` uses your quota.

~~~powershell
git clone https://github.com/nengquqiaoxiaoyun/calendar-agent-bridge.git
cd calendar-agent-bridge
codex login status
$notes = "$HOME\AI Tasks"
New-Item -ItemType Directory -Force $notes | Out-Null
$day = Get-Date -Format yyyy-MM-dd
"@codex 00:00`nDraft three questions for a first interview with a teacher." | Out-File "$notes\$day Interview.md" -Encoding utf8 -NoClobber
python -I bridge.py --folder $notes
python -I bridge.py --folder $notes --run
Get-Content "$notes\answers\*.txt" -Encoding utf8
~~~

`00:00` makes today's example due immediately. Expect `delivered`, then `idle` on another run. The source file stays intact. Choose a private folder that only you can edit.

## Connect Google Calendar

1. Clone the repository and enter it as above. [Enable Calendar API](https://console.cloud.google.com/apis/library/calendar-json.googleapis.com) in your own Cloud project. Configure Google Auth Platform. In Testing, add the account you will sign in with under [Audience → Test users](https://console.cloud.google.com/auth/audience) to avoid `403 access_denied`.
2. Create a [Desktop app OAuth client](https://console.cloud.google.com/auth/clients). Keep the downloaded JSON outside the repository. Replace its filename and the IANA time zone below.
3. Run setup and select the calendar checkbox in the browser. The app verifies your email and requests [calendar.app.created](https://developers.google.com/workspace/calendar/api/auth). It creates a separate **AI Tasks** calendar and stores credentials in the OS keyring. Keep the profile private and the calendar unshared.

~~~powershell
py -3.13 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-google.txt
$profileDir = "$env:LOCALAPPDATA\CalendarAgentProfiles\Google"
& $py -I bridge.py --google $profileDir --setup "$HOME\Downloads\client_secret_example.json" --timezone Asia/Shanghai
~~~

Create a timed event today in **AI Tasks** with no guests. Put the example above in its description and adjust the time. Only confirmed standard events created by your account after setup qualify. All-day events need an explicit time. Preview, process one due event and inspect local history.

~~~powershell
& $py -I bridge.py --google $profileDir
& $py -I bridge.py --google $profileDir --run
& $py -I bridge.py --google $profileDir --status
~~~

If access expires, repeat setup with the same profile and account to reconnect. [Testing mode](https://support.google.com/cloud/answer/15549945) can expire authorization after seven days. If an API request returns 403, check API enablement in the client’s project.

## Follow tasks in Codex Desktop (optional)

The default runner uses an isolated, temporary Codex CLI session. For a visible conversation, open a dedicated **Calendar Agent** thread in Codex Desktop and send a short greeting. Keep Desktop open on the same PC and account. Use the UUID of that thread, not its display name. You can copy the thread link and use just its UUID. Check that your CLI supports `codex queue --help` and the app server's `thread/turns/list` method.

After Google setup, run one due task and optionally install the minute worker with the same UUID.

~~~powershell
$work = Read-Host "Calendar Agent thread UUID"
& $py -I bridge.py --google $profileDir --work $work --run
.\install.ps1 -GoogleProfile $profileDir -PythonPath $py -WorkThread $work -Enable
~~~

For a compatible SQLite calendar use `--db PATH --work UUID --run` or `.\install.ps1 -Database PATH -WorkThread $work -Enable`. Markdown uses the default CLI runner. Reinstall without `-WorkThread` to switch back after pending jobs finish.

The calendar title shows progress. A quick run may skip a visible intermediate state.

| Title prefix | Meaning |
| --- | --- |
| ⏳ 等待执行 | Today's task is waiting for its time or a free thread |
| 📬 已投递 | The local queue accepted the message |
| 🟢 执行中 | The matching turn started |
| ✅ 已完成 | The final answer is in the original note |
| ❌ 执行失败 | Inspect the thread and logs before changing the instruction |
| ⚠️ 待核对 | Delivery or completion could not be confirmed. Check the Work before retrying |

**Privacy and permissions.** A Work keeps its conversation history and uses its own Desktop permissions. The CLI sandbox settings above do not restrict that thread. Use a dedicated low-permission Work and trusted, private calendars only. The local queue receives the prompt as a command argument, which can be visible to process monitors. Do not include secrets. Sources sharing a UUID share context.

The worker checks today's tasks and matches a unique request against the latest 12 turns. Keep unrelated messages out of this thread. If the queue is not consumed or a turn stays unfinished for 15 minutes, check the Work manually. A queued message might still run later. The bridge never resubmits it automatically. Editing or deleting a calendar item cannot cancel a message already sent.

## Run every minute on Windows

For the default CLI runner, choose **one** command for your source. For Desktop, use the command above with `-WorkThread`. Omit `-Enable` to preview. The installer copies the worker and registers a task for your logged-in account. Keep Python and Codex installed at the same paths. Repeat installation after upgrades.

~~~powershell
.\install.ps1 -GoogleProfile $profileDir -PythonPath $py -Enable
# Markdown
.\install.ps1 -Folder $notes -Enable
~~~

- Pause with `Disable-ScheduledTask -TaskName Calendar-Agent-Bridge-Google`. Resume with `Enable-ScheduledTask` and the same arguments. For Markdown use `Calendar-Agent-Bridge-Folder`. Background logs live under `%LOCALAPPDATA%\<task name>\bridge.log`.
- The PC must be awake and signed in. Each tick processes at most one due task starting today, after a 60-second editing buffer. Missed days are skipped. Markdown uses local time and skips existing instructions on first installation. Google uses the setup zone and can process eligible events created since setup.
- Keep the first line exact and add a nonempty body. Limit notes to 8,000 characters. Untagged entries are never sent to Codex. A changed instruction may count as a new task. A failed model call requires a deliberate edit to retry. A pending write can reuse a cached answer.
- Use one worker per source. Treat local history, cached answers and event contents as private. Review generated text before relying on it.

## Add another integration

Implement [CalendarProvider](providers.py) to list candidates, confirm freshness and write conditionally. Register the source in [bridge.py](bridge.py). To change agents, implement the plain-text contract in [runner.py](runner.py). Outlook and CalDAV do not have built-in adapters yet.

[MIT license](LICENSE)
