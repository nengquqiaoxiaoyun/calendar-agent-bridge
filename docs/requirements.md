# 任务与恢复

个人用户把会前准备写在日程或 Markdown中，期待下次打开原日程时就能看见可用的材料。首版仅支持一台登录的 Windows 主机和 Codex 文本准备。产品验证看用户是否能直接采用回答、节省多少时间。技术验收见[功能地图](feature-map.md)。

## 对接约定

```mermaid
flowchart LR
  A[Google Calendar / Markdown / SQLite] -->|日期和显式标记| B[分钟调度]
  B -->|锁和任务指纹| C[本地执行记录]
  C -->|到期| D[Codex CLI]
  D -->|缓存答案| C
  C -->|核对原记录并追加| A
```

- Google 按配置时区检查，Markdown 和 SQLite 按本机时间检查。Google 只查询专用日历当天活动，回写用 If-Match 核对 ETag。Markdown 先复核源文件，再将临时答案重命名到 answers 目录。Windows 后台每分钟检查，编辑后等待 60 秒，按触发时间处理，单次最多一条。
- SQLite 适配器仅适用于 Dayfolio v5。用 `python -I bridge.py --demo NEW_FOLDER` 创建隔离样例。用 `.\install.ps1 -Database PATH -Enable` 启用兼容任务。直接调用 `python -I bridge.py --db PATH` 仅预览当天候选项，不过滤历史执行记录。加 `--run` 即可手动处理一条，手动模式无编辑缓冲。不可多人共享数据库。
- `calendar_store.py` 只接受版本 5 的现有 SQLite 文件。查询 entries 的 id、day、title、notes、completed、updated_at，按 position 排序。事务外等待模型。回写使用 BEGIN IMMEDIATE 重新核对原行，更新 notes 和 UTC updated_at，并将 calendar_state 中 singleton=1 的 revision 加一。任何一步失败均回滚。若编辑器有未保存内容，按 Dayfolio 冲突恢复流程保留草稿。
- `runner.prepare(prompt, timeout, executable)` 接收包含 date、title、task 的 JSON 字符串，返回 1 至 12000 字符的纯文本或抛出异常。接入其他 Agent 时只替换这一层，保持无交互、限定权限和超时。不要把日历输入拼进 Shell 命令。Markdown 围栏按结果动态加长。
- `install.ps1` 在同一用户登录时运行，重复触发忽略新实例。单次 CLI 默认 180 秒，计划任务上限 5 分钟。通知只包含固定状态。长期停机、节假日跳过、费用预算和跨机调度留待后续。

## 状态与恢复

| 状态 | 意义 | 动作 |
|---|---|---|
| idle / busy | 无到期任务或另一实例持有文件锁 | 等下一轮 |
| skipped | 启用前已有相同指令 | 有意执行时改写指令 |
| running / interrupted | 正在执行或进程异常退出 | 核对用量，避免重复调用。确认重试时修改时间或正文 |
| failed | CLI 路径、登录、网络、超时或输出异常 | 检查日志、登录状态和安装路径，修复后修改时间或正文 |
| ready | 模型已返回，尚未写入 | 若库暂时锁定，当天同一指令下轮复用答案。改动或过期后不自动发布旧答案 |
| changed | 执行中原记录已变 | 阅读新日程，不发布旧回答 |
| delivered | 答案已保存 | 在原日程或 answers 目录查看，确认是否有用 |

状态与日历分库，无法保证远程调用恰好一次。持有文件锁时只允许一个实例处理。若回写已提交但进程来不及更新状态，正文结果标题会阻止重复调用，状态可能仍显示 ready。不要通过清空执行记录来重试。


## 桌面 Work 模式

`--work UUID` 只支持 Google 和兼容 SQLite，要求同一用户运行 Codex Desktop，专用会话已初始化且可消费 `codex queue`。本机 app-server 使用标准输入输出读取 `thread/turns/list`。不依赖私有历史文件。Work 保留聊天上下文并继承桌面会话权限，不能依靠提示词实现权限隔离。安装时使用标准 Python venv，避免部分 pythonw 仍创建控制台。

- 同一用户同一 UUID 共用文件锁。每轮只处理一个到期任务，竞争时下一轮再查。标题状态前缀不进入任务指纹，程序自己的等待更新用修改时间核对。用户改写指令会产生新任务，已入队的消息无法撤销。
- waiting 表示等待时间或会话。提交前写 submitting，确认入队后写 queued。意外中断且未确认投递时记 uncertain。进程从最近 12 轮查找带随机编号的用户消息，找到对应的开始时间后才标 work_running。另一进程读取未结束的回合时可能临时得到 interrupted。
- 首轮最多观察 45 秒，后续每次最多观察 10 秒，轮询间隔 2 秒。完成时间、成功状态和唯一最终答复齐全才缓存 ready。回写使用 Google If-Match 或 SQLite 事务复核。无法确认投递或观察超时 15 分钟时标记待核对，避免重复计费。检查时间限于日程当天。手动核对桌面记录后再决定是否修改指令。
