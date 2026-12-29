# Dayfolio Agent Bridge

**把准备工作写进日历，到点再看答案。**

A local Windows scheduler for Dayfolio. Mark an entry, let Codex prepare a short briefing, and read it in the same note.

明早十点要讨论产品，今天想到的三个问题却散在几个对话里。打开 Dayfolio，在明天的日程正文写下：

```text
@codex 09:30

十点讨论错题复习工具。家长要把错题印在纸上，孩子每天只有 15 分钟。
请比较手工选题和自动选题，给出三个现场能验证的问题。
```

09:30 是**开始准备**的时间。电脑已登录、任务到期后，Bridge 调用本机 Codex CLI，再把回答作为文本块追加到这条日程。保留原文和完成状态。Windows 尝试发出桌面通知，实际显示取决于系统设置。切回 Dayfolio 或结束编辑后查看。

## 先跑一次

需要 Windows、桌面版 Python 3.7+（建议使用受支持的新版，含 pythonw.exe）、已登录的原生 Codex CLI。实测版本为 Windows PowerShell 环境、Python 3.7.7 和 codex-cli 0.180.0-alpha.5.1。仅使用 Python 标准库。演示不需要 Dayfolio 安装包。

```powershell
git clone https://github.com/nengquqiaoxiaoyun/dayfolio-agent-bridge.git
cd dayfolio-agent-bridge
codex login status
python -I -X utf8 bridge.py --demo .local/first --run
python -I bridge.py --db .local/first/calendar.sqlite3 --status
python -I -X utf8 -c "import sqlite3; print(sqlite3.connect('file:.local/first/calendar.sqlite3?mode=ro',uri=True).execute('select notes from entries order by position').fetchone()[0])"
python -I bridge.py --db .local/first/calendar.sqlite3 --run
```

首次会**真实调用模型并消耗账号额度**。预期依次看到 `delivered`、时间和状态、含三条问题的中文回写、`idle`。演示目录必须不存在，重复演示请换目录。只体验解析时去掉第一条 Python 命令的 `--run`。如提示 CLI 不兼容，检查 `codex exec --help` 和 `codex features list`，不要关闭沙箱。

## 接入 Dayfolio

只连接自己管理的本地 **Dayfolio SQLite v5** 日历。先备份。网页预览、Google Calendar、共享订阅和 MCP 暂未接入。Dayfolio 应用独立提供，本仓库包含可运行的样例日历。

```powershell
# 只预览时间和任务指纹，不发送、不修改日程
.\install.ps1
# 可选：一次性演示计划任务，20 秒后在独立目录调用 Codex
.\install.ps1 -Demo -Enable
# 真实日历，明确开启
.\install.ps1 -Enable
```

默认路径为 `%APPDATA%\app.dayfolio.desktop\calendar.sqlite3`。可用 `-Database` 指定已有文件，或用 `-CodexPath` 指定原生 codex.exe。用桌面 Python，确保 python.exe 和 pythonw.exe 在同一目录。安装会将已审阅的四个运行文件复制到 `%LOCALAPPDATA%\Dayfolio-Agent-Bridge`，以当前用户的普通权限运行。升级本仓库或 Codex 路径变化后重新运行安装命令。

1. 在桌面日历选好日期，正常填写标题和正文，最后在**正文第一行**加 `@codex HH:MM`，使用半角空格和本机 24 小时时间。任务从下一行开始。不要放在代码块或标题中。
2. 点到别处完成保存。登录时和每分钟检查一次，最近编辑过的任务等待约 60 秒。只处理当天未完成的日程，跨日看起始日。错过时刻可在当天补跑，前一天的任务不会补发。每轮最多一条，睡眠或关机时无法执行。
3. 取消时删除标记、删除日程或标为完成。执行中的调用可能已经消耗额度，旧结果不会覆盖已保存的新内容。要再次执行，删除整段结果并修改时间或指令。只改颜色不会重跑。
4. 首次安装时已有的标记会跳过。正文上限 8000 字符，空指令、无效时间和包含保留标题 `## Dayfolio Agent · ` 的正文会跳过。没有匹配项时不会启动 Codex。

## 检查和停用

```powershell
$n = 'Dayfolio-Agent-Bridge'
Get-ScheduledTaskInfo -TaskName $n
$db = "$env:APPDATA\app.dayfolio.desktop\calendar.sqlite3"
python -I bridge.py --db $db --status
Get-Content "$env:LOCALAPPDATA\Dayfolio-Agent-Bridge\bridge.log" -Tail 10
Disable-ScheduledTask -TaskName $n
# 恢复时执行 Enable-ScheduledTask -TaskName $n
```

日志在首次非空闲事件后生成。计划任务返回 0 包括空闲轮次，交付要看 `delivered` 和日程正文。卸载时先停用，等待运行结束后执行 `Unregister-ScheduledTask -TaskName $n`。演示任务名多一个 `-Demo`。卸载不删除日程、历史或本地文件。

## 数据与边界

- 只有自己编写且允许发送的任务才应使用标记。**任何可以写入此库的人都能触发调用**。请勿连接不受信的同步源或导入含指令的外部日历。标题、日期与标记后的全部正文会发送给 Codex 模型服务，勿写密钥、客户数据或私人资料。
- 通过标准输入传递任务，在临时目录运行临时会话，指定只读沙箱、禁用审批请求、联网搜索、Shell、应用和插件。不会自动接续当前聊天。CLI 可能受本机版本和托管策略影响。此功能用于草拟材料，不能用作执行外部操作的授权。
- 状态存在日历旁的 `.calendar.sqlite3.bridge`。任务按 ID、日期、标题、正文去重。等待回写的回答可能以明文留在本地；请保护该目录。只在一台机器上调度同一日历。
- 失败时看 [运行机制和恢复](docs/requirements.md)。开发与验收见 [功能地图](docs/feature-map.md)。本工具直接适配数据库结构，Dayfolio 升级后请先用隔离副本核对。

[MIT License](LICENSE)
