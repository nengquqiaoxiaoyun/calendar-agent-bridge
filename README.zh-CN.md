# Calendar Agent Bridge

[English](README.md) · 简体中文

**把任务写进日历，到点收一份草稿。** 比如上午 10 点要访谈老师，在 Google 日历的 **AI Tasks** 中创建活动，说明这样写。

~~~text
@codex 09:30
我要访谈老师，了解纸质练习单的使用体验。
请准备五个开放式问题，每题附一个追问。
~~~

9 点半，Windows 电脑上的程序会把日期、标题和任务正文交给已登录的 Codex CLI，答案会追加到原活动说明下方。你也可以安排会议议程、出差清单或学习练习。请把必要资料写进正文，默认 CLI 模式关闭了网页搜索、命令执行和外部应用。想在同一个对话里跟进进度，见下方的桌面端接入说明。

| 来源 | 如何指定时间 | 去哪里看答案 |
| --- | --- | --- |
| Google 日历 | 说明首行写 `@codex`，按活动开始时间触发。也可写 `@codex HH:MM` 指定当天时间 | 专用日历里的原活动 |
| Markdown | 文件名为 `YYYY-MM-DD 标题.md`，首行写 `@codex HH:MM` | 同目录下的 `answers/` 文件夹 |
| 已有 SQLite 集成 | [适配的结构和命令](docs/requirements.md) | 原记录正文 |

## 先用一个文件试跑

在 Windows PowerShell 中使用 Git、Python 3.13 和新版 [Codex CLI](https://developers.openai.com/codex/cli/)，确保能直接运行这些命令。首次使用先运行 `codex login`。预览只列出候选任务，加上 `--run` 会消耗账号额度。

~~~powershell
git clone https://github.com/nengquqiaoxiaoyun/calendar-agent-bridge.git
cd calendar-agent-bridge
codex login status
$notes = "$HOME\AI Tasks"
New-Item -ItemType Directory -Force $notes | Out-Null
$day = Get-Date -Format yyyy-MM-dd
"@codex 00:00`n准备三个初次访谈老师时可以问的问题。" | Out-File "$notes\$day Interview.md" -Encoding utf8 -NoClobber
python -I bridge.py --folder $notes
python -I bridge.py --folder $notes --run
Get-Content "$notes\answers\*.txt" -Encoding utf8
~~~

今天的 `00:00` 已经过了，可以立即执行。第一次应显示 `delivered`，再执行一次应显示 `idle`。原文件保持不变。请选择只有自己能编辑的私人目录。

## 接入 Google 日历

1. 按上方命令克隆仓库并进入目录。用自己的 Google Cloud 项目[启用 Calendar API](https://console.cloud.google.com/apis/library/calendar-json.googleapis.com)，配置 Google Auth Platform。如果应用处于测试状态，在[目标对象 → 测试用户](https://console.cloud.google.com/auth/audience)中添加登录邮箱，避免出现 `403 access_denied`。
2. 创建[桌面应用 OAuth 客户端](https://console.cloud.google.com/auth/clients)，把下载的 JSON 放在仓库外。将下方文件名和时区替换为自己的配置。
3. 运行命令并在浏览器中勾选日历权限。程序核对邮箱，申请 [calendar.app.created](https://developers.google.com/workspace/calendar/api/auth) 权限，创建独立的 **AI Tasks** 日历。凭据保存在系统凭据管理器。请勿共享该日历或配置目录。

~~~powershell
py -3.13 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-google.txt
$profileDir = "$env:LOCALAPPDATA\CalendarAgentProfiles\Google"
& $py -I bridge.py --google $profileDir --setup "$HOME\Downloads\client_secret_example.json" --timezone Asia/Shanghai
~~~

在 **AI Tasks** 中创建今天的定时活动，不添加访客。将开头的示例粘贴进说明并调整时间。只处理授权配置完成后本人创建、已确认的普通活动。全天活动需要显式指定时间。依次预览、运行一条到期任务、查看历史。

~~~powershell
& $py -I bridge.py --google $profileDir
& $py -I bridge.py --google $profileDir --run
& $py -I bridge.py --google $profileDir --status
~~~

[测试模式](https://support.google.com/cloud/answer/15549945?hl=zh-Hans)下授权可能在七天后失效。用同一账号、同一配置目录重新运行授权命令即可重连。如果创建日历时报 API 未启用，请在客户端所属项目启用该服务，生效后重试同一命令。

## 在 Codex 桌面端查看任务（可选）

默认模式每次启动一个独立的临时 CLI 会话。想让任务都出现在同一个 Work，可先在 Codex 桌面端新建专用的 **Calendar Agent** 对话，发条消息完成初始化。保持桌面端打开，使用同一台电脑和同一登录账号。复制会话链接中的 UUID，不能用显示名称替代。CLI 需支持 `codex queue --help` 和本地服务的 `thread/turns/list` 接口。

完成 Google 配置后，先运行一条到期任务。最后一行会将同一个 Work 用于每分钟的后台检查。

~~~powershell
$work = Read-Host "Calendar Agent thread UUID"
& $py -I bridge.py --google $profileDir --work $work --run
.\install.ps1 -GoogleProfile $profileDir -PythonPath $py -WorkThread $work -Enable
~~~

兼容的 SQLite 日历可以使用 `--db 路径 --work UUID --run`，或通过 `.\install.ps1 -Database 路径 -WorkThread $work -Enable` 安装。Markdown 沿用默认 CLI 模式。要恢复原模式，先等在途任务完成，再去掉 `-WorkThread` 重新安装。

状态显示在日历标题开头。运行较快时，中间状态可能一闪而过。

| 标题前缀 | 含义 |
| --- | --- |
| ⏳ 等待执行 | 今天的任务尚未到点，或正在等待会话空闲 |
| 📬 已投递 | 本机队列已接收消息 |
| 🟢 执行中 | 该任务对应的对话回合已开始 |
| ✅ 已完成 | 最终答案已写回原正文 |
| ❌ 执行失败 | 请先查看 Work 和日志，再决定是否修改指令重试 |
| ⚠️ 待核对 | 无法确认投递或完成情况，先查看 Work，避免重复执行 |

**隐私与权限**　Work 会保留历史，使用桌面会话本身的权限。默认 CLI 的沙箱设置不约束这个会话。请使用权限受限的专用 Work 和可信的私人日历。投递时任务文本会作为本机命令行参数传递，进程监控工具可能看见，请勿包含密钥。同一 UUID 的多个来源共享上下文。

程序只处理当天的任务，用唯一编号在最近 12 轮对话中匹配结果。请避免在专用 Work 中穿插无关对话。如果 15 分钟仍未确认开工或完成，请手动检查 Work。已经入队的消息可能稍后才会运行，程序不会自动重发。编辑或删除日程无法撤回已经投递的消息。

## 在 Windows 每分钟自动检查

默认 CLI 模式按来源选择下面的一条命令。桌面模式请用上一节带 `-WorkThread` 的安装命令。去掉 `-Enable` 可以只预览。安装脚本复制程序并为当前登录用户注册计划任务。请保留 Python 环境和 Codex 路径，程序升级后重新安装。

~~~powershell
.\install.ps1 -GoogleProfile $profileDir -PythonPath $py -Enable
# Markdown
.\install.ps1 -Folder $notes -Enable
~~~

- 用 `Disable-ScheduledTask -TaskName Calendar-Agent-Bridge-Google` 暂停。恢复时将命令名换成 `Enable-ScheduledTask`。Markdown 的任务名为 `Calendar-Agent-Bridge-Folder`。日志在 `%LOCALAPPDATA%\<任务名>\bridge.log`。
- 电脑需开机、保持唤醒并登录。每轮最多执行一条当天到期的任务，编辑后等 60 秒再处理，跨天不补跑。Markdown 使用电脑时间，首次安装跳过已有指令。Google 使用设置时指定的时区，可能执行配置完成后新建的到期任务。
- 首行格式必须准确，下一行开始写任务，总长不超过 8,000 字符。普通日程不会发送给模型。修改指令可能触发新任务。调用失败需主动修改指令才会重试，回写暂时失败可复用缓存答案。
- 每个来源只在一台电脑运行。请保护执行记录、缓存答案和日历内容，使用前核对生成结果。

## 扩展其他日历或 Agent

实现 [CalendarProvider](providers.py) 的候选查询、执行前复核和有条件回写，在 [bridge.py](bridge.py) 注册来源。替换 Agent 可参照 [runner.py](runner.py) 的纯文本接口。目前尚未内置 Outlook 和 CalDAV 适配器。

[MIT 许可证](LICENSE)
