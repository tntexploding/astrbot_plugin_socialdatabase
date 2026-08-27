# Changelog

本项目遵循语义化版本。

## 0.8.3 - 2026-08-27

- 增加默认空的 `allowed_group_ids`，所有单群与批量采集都在实际 OneBot 调用前
  执行白名单检查。
- 增加默认关闭的 `collect_all_enabled`，批量采集开启后仍只处理白名单群。
- 全部管理员命令显式调用 `event.stop_event()`，避免命令继续进入 LLM 流程。

## 0.8.2 - 2026-08-25

- 按 AstrBot 当前插件分发规范补齐方形透明 `logo.png`、市场展示信息和发布清单。
- 统一 `metadata.yaml` 与包内版本号，并增加市场身份、资源和发布包约束测试。
- 明确插件的数据采集触发条件、传输边界和管理员责任。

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
