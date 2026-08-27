# 发布到 AstrBot 插件市场

本文件供仓库维护者使用。用户安装、配置和命令说明见 [README](README.md)。

## 固定身份

插件市场以 `metadata.yaml` 中的 `author/name` 作为全局身份。此项目的固定值为：

| 字段 | 值 |
| --- | --- |
| `plugin_id` | `tntexploding/astrbot_plugin_socialdatabase` |
| `author` | `tntexploding` |
| `name` | `astrbot_plugin_socialdatabase` |
| `version` | `0.8.3` |
| `repo` | `https://github.com/tntexploding/astrbot_plugin_socialdatabase` |
| `support_platforms` | `aiocqhttp` |
| `astrbot_version` | `>=4.17,<5` |

不要为展示效果修改 `author` 或 `name`；市场展示使用 `display_name`。

## 发布前检查

1. 确认 `master` 已包含待发布代码，工作区干净，GitHub Actions 全部通过。
2. 确认 `metadata.yaml`、`__init__.py`、Changelog 和 Git 标签版本完全一致。
3. 运行 `python -m ruff format --check .`、`python -m ruff check .` 和
   `python -m pytest`。
4. 确认仓库根目录包含 `main.py`、`metadata.yaml`、`requirements.txt`、
   `_conf_schema.json` 和 `logo.png`，且发布 ZIP 不超过 16 MiB。
5. 在真实 AstrBot `>=4.17,<5`、OneBot v11 `aiocqhttp` 和测试用
   SocialDatabase 服务上完成一次联合调试；不要把真实令牌或群成员数据提交到仓库。
6. 创建与元数据版本相同的签名或附注标签，并发布对应 GitHub Release。

## 提交市场

1. 登录 [AstrBot Cloud 插件发布页](https://cloud.astrbot.app/publish)。
2. 提交本仓库地址，并让平台从根目录 `metadata.yaml` 解析信息。
3. 在生成的市场变更中核对 `plugin_id`、`author`、`name`、`version`、`repo`
   与上表完全一致；`repo` 必须保持 HTTPS GitHub 仓库地址。
4. 等待官方市场 CI 完成仓库克隆、依赖安装和 AstrBot 加载检查，再合并或确认发布。

当前规范以 AstrBot 官方的
[插件开发指南](https://docs.astrbot.app/dev/star/plugin-new.html)、
[发布指南](https://docs.astrbot.app/dev/star/plugin-publish.html)和
[插件市场 JSON 规范](https://docs.astrbot.app/dev/plugin-market/2026-06-27.html)
为准。若官方规范变化，应先更新本清单和自动化检查，再发布新版本。
