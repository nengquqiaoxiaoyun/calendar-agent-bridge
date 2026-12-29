# Dayfolio Agent Bridge

[English](README.md) · **简体中文**

**在日历里写一句任务，让 Codex 到点准备材料，再把答案写回同一条日程。**

Dayfolio 是一款 Windows 桌面日历。左页是月历，右页是选中日程的 Markdown 手记。比如，你可以在周四的格子里建一条「产品讨论」，再在右页写下要讨论的问题。日程和手记保存在本机。

这个仓库开源的是连接日历和 Codex 的后台程序 **Bridge**。Dayfolio 桌面应用单独开发，源码尚未公开，本仓库不含安装包。**没有 Dayfolio 也能跑完整演示**，程序会创建一个只含两条虚构日程的本地数据库。

[直接试用样例日历](#没有-dayfolio怎么试)

## 它能帮我做什么？

- **开会前**，把零散的记录整理成议程和待决事项。
- **访谈前**，把产品想法变成能直接问用户的问题。
- **复习前**，把粘贴到手记里的学习材料变成一份小测验。

假设你明天 10 点开会。今天就可以在明天的日程正文里写好任务：

```text
@codex 09:30

十点要讨论错题复习工具。家长要把错题印在纸上，孩子每天只有 15 分钟。
请列出三个适合在现场问家长的问题。
```

09:30 是**开始准备的时间**。电脑开着、用户已登录时，Bridge 会在到点后调用 Codex，把回答追加在原文下方。你打开日程，就能看到类似这样的内容：

> **Dayfolio Agent · 09:31**
>
> 1. 上次打印练习卷时，从挑题到拿到纸质版花了多久？
> 2. 如果孩子今天只有 15 分钟，您会优先挑哪些题？为什么？
> 3. 如果系统自动选了五道题，您会换掉哪一道？

原文和完成状态保持不变。没有标记的日程会跳过。回答只依据这条日程提供的材料生成，不会自动读取聊天历史或联网查资料。

## 没有 Dayfolio，怎么试？

| 你手头有什么 | 可以体验什么 |
|---|---|
| Windows 和 Python | 创建样例日历，查看哪条日程会触发，不需要 Codex 账号 |
| 再加上已登录的 Codex CLI | 生成真实答案，并从样例日历读回结果 |
| 已经在用 Dayfolio 桌面版 | [开启每分钟自动检查](#接入-dayfolio)，在日历里收取结果 |

### 第一步：只看识别结果，免费且离线

用 Git 下载项目，或从 GitHub 页面选择 **Code → Download ZIP**，解压后在项目目录打开 PowerShell。使用 Python 3.7+，推荐仍受支持的版本，无需安装第三方 Python 包。

```powershell
git clone https://github.com/nengquqiaoxiaoyun/dayfolio-agent-bridge.git
cd dayfolio-agent-bridge
```

如果已经解压 ZIP，跳过上面两行，直接运行：

```powershell
python -I -X utf8 bridge.py --demo .local/first
```

命令会新建一条带任务的「开源项目第一次讨论」和一条「普通日程」。看到一行类似 `09:30 due 102335530f` 和 `preview`，代表只有第一条被识别为到期任务。时间和编号每次不同。此时没有安装后台任务，也没有调用模型。

演示目录必须是新目录。如果已创建，直接继续第二步，或把命令中的 `.local/first` 统一换成新路径。

### 第二步：让 Codex 真正执行一次

请在创建样例的当天继续操作。这一步需要已登录的原生 Codex CLI，会把样例任务发给模型并消耗账号额度。你可以在同一个 PowerShell 窗口里继续：

```powershell
codex login status
$db = '.local/first/calendar.sqlite3'
python -I bridge.py --db $db --run
python -I bridge.py --db $db --status
```

看到 `delivered` 后，用下面这条命令只读查看两条日程。第一条应该多出三条讨论问题，第二条仍保留原文。

```powershell
python -I -X utf8 -c "import sqlite3; db=sqlite3.connect('file:.local/first/calendar.sqlite3?mode=ro',uri=True); [print(title, notes, sep=chr(10)) for title,notes in db.execute('select title,notes from entries order by position')]"
```

再运行一次 `python -I bridge.py --db $db --run`，预期返回 `idle`，不会重复调用。想体验 Windows 到点自动执行，可选用 `.\install.ps1 -Demo -Enable`，它会另建一份样例，约 20 秒后自动调用一次 Codex。

实测环境为 Windows、Python 3.7.7 和 codex-cli 0.180.0-alpha.5.1。如提示 CLI 不兼容，检查 `codex exec --help` 和 `codex features list`，不要关闭沙箱。

## 接入 Dayfolio

**只接入自己控制的日历。** 任何有写入权限的人都能触发调用。标题、日期与标记后的全部正文会发送给 Codex，请勿写入敏感信息。

以下步骤只适用于已经安装 Dayfolio 桌面版的用户。Bridge 直接读写本机 SQLite v5 日历，启用前先备份。Google Calendar、Outlook、网页预览和共享订阅暂不支持。要适配其他日历，可从[日历读写约定](docs/requirements.md#对接约定)和 [calendar_store.py](calendar_store.py) 开始。

```powershell
# 只预览时间和任务指纹，不发送、不修改日程
.\install.ps1
# 确认要连接真实日历后再执行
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

| 运行状态 | 如何处理 |
|---|---|
| idle | 当前没有可执行任务，检查日期、标记和时间 |
| delivered | 已回写，结束编辑后重新查看日程 |
| changed | 原日程已变更，旧回答没有覆盖新内容 |
| ready | 已有缓存答案，当天可再次尝试写入，无需重新调用模型 |
| failed / interrupted | 检查登录状态、CLI 版本和额度，修复后修改时间或指令重试 |

## 数据与边界

- 只有自己编写且允许发送的任务才应使用标记。**任何可以写入此库的人都能触发调用**。请勿连接不受信的同步源或导入含指令的外部日历。标题、日期与标记后的全部正文会发送给 Codex 模型服务，勿写密钥、客户数据或私人资料。
- 通过标准输入传递任务，在临时目录运行临时会话，指定只读沙箱、禁用审批请求、联网搜索、Shell、应用和插件。不会自动接续当前聊天。CLI 可能受本机版本和托管策略影响。此功能用于草拟材料，不能用作执行外部操作的授权。
- 状态存在日历旁的 `.calendar.sqlite3.bridge`。任务按 ID、日期、标题、正文去重。等待回写的回答可能以明文留在本地；请保护该目录。只在一台机器上调度同一日历。
- 对接其他日历先看 [日历读写](calendar_store.py)，替换 AI 工具先看 [执行器](runner.py)，调度逻辑见 [调度入口](bridge.py)。失败时看 [运行机制和恢复](docs/requirements.md)。开发与验收见 [功能地图](docs/feature-map.md)。本工具直接适配数据库结构，Dayfolio 升级后请先用隔离副本核对。

[MIT License](LICENSE)
