"""Single-turn Codex adapter. The calendar is never a working directory."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def prepare(prompt, timeout, executable=None):
    exe = executable or shutil.which("codex.exe" if os.name == "nt" else "codex")
    if not exe or not Path(exe).is_file():
        raise RuntimeError("Codex CLI not found")
    exe = str(Path(exe).resolve())
    command = [
        exe, "-a", "never", "exec", "--sandbox", "read-only",
        "--skip-git-repo-check", "--ephemeral", "--ignore-user-config",
        "--web-search", "disabled", "--disable", "shell_tool",
        "--disable", "apps", "--disable", "plugins", "--disable", "multi_agent",
        "-c", "project_doc_max_bytes=0",
    ]
    instructions = (
        "Prepare a concise plain-text briefing for the calendar owner in their language. "
        "Use only the supplied task. No tools, commands, external actions or links. "
        "Do not claim to have accessed other records. Mark unknowns explicitly.\n\n"
    )
    with tempfile.TemporaryDirectory(prefix="dayfolio-run-") as folder:
        output = Path(folder) / "answer.txt"
        command.extend(["-o", str(output), "-"])
        run = subprocess.run(
            command, cwd=folder, input=(instructions + prompt).encode("utf-8"),
            timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        if run.returncode:
            # Do not log raw CLI diagnostics: they may echo the prompt
            error = run.stderr.lower()
            reason = "check CLI version and login"
            if b"unexpected argument" in error or b"unknown feature" in error:
                reason = "unsupported Codex CLI flags"
            elif b"401" in error or b"unauthorized" in error:
                reason = "check codex login status"
            elif b"429" in error or b"usage limit" in error:
                reason = "quota or rate limit"
            elif b"connection" in error or b"stream disconnected" in error:
                reason = "connection failed"
            raise RuntimeError("Codex exit {}: {}".format(run.returncode, reason))
        answer = output.read_text(encoding="utf-8").strip()
        if not answer or len(answer) > 12000 or "\x00" in answer:
            raise RuntimeError("empty or invalid answer")
        return answer
