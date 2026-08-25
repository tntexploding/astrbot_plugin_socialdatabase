# Changelog

本项目遵循语义化版本。

## 0.8.1 - 2026-08-25

- 修复 Python 3.10 中后台队列在首次空闲超时后退出的问题。
- 在插件激活和 WebUI 热重载时通过 `initialize()` 启动后台上传任务。
- 增加与 SocialDatabase `v0.8.0` 配套的真实环境联合调试入口。

## 0.8.0 - 2026-08-25

- 从 SocialDatabase 主仓库分离为独立 AstrBot 插件仓库。
- 支持管理员按需采集当前群或全部群，并按群生成 JSON v1 批次。
- 使用 AstrBot `plugin_data` 持久化 pending/rejected 队列。
- 支持 HTTP 超时、状态分类、指数退避和稳定批次身份重试。
- 提供独立测试、Ruff 检查、CI 和版本化 HTTP 契约快照。
