# 功能地图

[使用说明](../README.md) · [任务与恢复](requirements.md)

| 编号 | 用户目标和前提 | 入口与可见结果 | 反例 | 关联实现 |
|---|---|---|---|---|
| F01 | 用隔离日历试写 | --demo 新目录显示候选时间 | 已存在目录拒绝覆盖 | calendar_store.create_demo，F02 |
| F02 | 给当天日程指定时间 | 正文首行 @codex HH:MM，到点后处理 | 普通、未来、已完成、缺正文均不调用 | candidates、due，F03 |
| F03 | 自动准备材料 | --run 返回 delivered，状态和日历可查 | 找不到 CLI 时失败，重复轮询不自动扣费 | runner.prepare，F04 |
| F04 | 防止重复执行 | 同库同时启动，第二个返回 busy | 中断后不自动重发；已完成再扫为 idle | bridge.exclusive、process，F05 |
| F05 | 核对结果 | 正文末尾出现答案，revision 增加一次 | 执行中完成日程，原文不变 | calendar_store.deliver，F02 |
| F06 | 开启和暂停后台 | install.ps1 指定来源并加 -Enable，检查下一次运行、通知和正文 | 预览不安装，旧任务跳过，禁用后不再调度 | install.ps1、notify.ps1，F01–F05 |
| F07 | 使用 Markdown | --folder 解析当天文件，结果独立保存在 answers | 跳过链接、未标记和未来文件 | providers.FolderCalendar，F02–F04 |
| F08 | 单独授权日历 | --google 目录 --setup 桌面客户端文件，创建 AI Tasks | 未勾选日历权限则停止，API 未开启可复用授权重试 | google_calendar.authorize，F06 |
| F09 | 处理本人 Google 活动 | @codex 使用开始时间，指定 HH:MM 时优先使用该时间 | 忽略访客、他人、取消事件，版本冲突不覆盖 | GoogleCalendar，F02–F05 |
| F10 | 同一桌面 Work 接收日历任务 | --work UUID 通过本机队列投递，按唯一编号查找最终消息 | 无效会话不回退到 CLI，不匹配其他答复 | desktop.Desktop，bridge.run_work，F03–F06 |
| F11 | 在日历看进度 | Google 和 SQLite 标题显示等待、已投递、执行中、已完成 | 版本冲突不覆盖，失败和待核对不自动重投 | progress、complete，F02、F04、F05、F09 |
| F12 | 后台无终端 | -WorkThread 绑定现有会话，检查 pythonw 的 GUI 标记 | 控制台启动器拒绝安装 | install.ps1，F06 |

## 手动验收

用 README 的新目录示例，先预览、再执行、重复扫描，核对结果与普通日程。另建一份演示库，以不存在的 --codex 路径验证失败状态。并发和取消在独立库中复核。Windows 先用 -Demo -Enable 验证登录账户与无窗口运行，再决定是否接入自己的日历。区分实际回写、桌面显示、通知送达和用户是否采纳。


用独立目录检查 F07，核对源文件及答案。用专用 AI Tasks 的合成事件验收 F08–F09，核对原描述、追加结果和重复轮询。


在专用 Work 用两条不同的合成指令检查唯一编号和最终消息。交叉验证两种来源的状态、同一会话互斥、重复扫描、无效 UUID 和修改日程时的条件回写。
