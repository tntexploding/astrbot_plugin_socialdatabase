# SocialDatabase 数据同步

这是一个独立的 [AstrBot](https://github.com/AstrBotDevs/AstrBot) 插件。它通过
OneBot v11 `aiocqhttp` 适配器按需读取群成员，把每个群转换为一个版本化 JSON
批次，并通过 HTTP 上传给
[SocialDatabase](https://github.com/tntexploding/SocialDatabase)。

插件与服务端没有 Python 代码依赖：插件只负责采集、持久排队和 HTTP 发送；
SocialDatabase 只负责认证、校验、幂等导入、非破坏合并和查询。两者的唯一接口
是 `POST /api/v1/imports/json`。

## 要求

- AstrBot `>=4.17,<5`
- OneBot v11 `aiocqhttp` 平台适配器
- 可访问的 SocialDatabase HTTP 服务；公网部署必须使用 HTTPS

## 安装

在 AstrBot WebUI 中使用仓库地址安装：

```text
https://github.com/tntexploding/astrbot_plugin_socialdatabase
```

也可以在 AstrBot 根目录手动安装：

```bash
cd data/plugins
git clone https://github.com/tntexploding/astrbot_plugin_socialdatabase.git
```

然后在 WebUI 重载插件。AstrBot 会依据仓库根目录的 `requirements.txt` 安装
`aiohttp`。不要只复制 `main.py`；辅助模块、配置 Schema 和依赖文件都必须保留。

## 配置

插件通过 AstrBot WebUI 管理 `_conf_schema.json` 中的配置：

- `server_url`：SocialDatabase 根地址，不要附加 API 路径。
- `api_token`：服务端 Bearer 令牌；留空时仍允许采集入队，但不会上传。
- `producer`：稳定的数据生产方名称，默认 `astrbot-socialdatabase`。
- `request_timeout_seconds`：OneBot 调用和 HTTP 请求总超时。
- `retry_interval_seconds`：首次重试及空闲轮询间隔。
- `max_attempts_per_cycle`：每轮最多处理的待发送批次数。
- `no_cache`：禁用 OneBot 群信息缓存，并为 HTTP 请求发送 `no-store`。

令牌保存在 AstrBot 的插件配置中，不应写入本仓库、日志或问题报告。

## 管理员命令

- `/socialdb_collect`：采集当前群，每群生成一个 JSON v1 批次。
- `/socialdb_collect_all`：顺序采集机器人已加入的全部群，每群独立入队。
- `/socialdb_flush`：忽略退避时间，立即尝试当前队列的一轮批次。
- `/socialdb_status`：显示 pending、rejected、令牌配置状态和最近上传结果；不显示令牌值。

插件不会自动定时采集。后台任务只重试已经持久化的批次。

## 队列与故障恢复

采集命令返回成功前，会先把批次原子写入 AstrBot 官方约定的数据目录：

```text
data/plugin_data/astrbot_plugin_socialdatabase/
├── pending/
└── rejected/
```

该目录不位于插件源码中，更新或重装插件不会覆盖待发送批次；部署时应把它纳入
AstrBot 备份。网络超时、401、403、429 和服务端故障会保留原始
`producer + batch_id` 并指数退避。HTTP 200/201 确认后删除 pending 文件；
400、409、413、415、422 会移入 rejected 并保存错误原因。

服务端导入历史是成功批次的权威记录。不要直接修改已经被服务端接受过的稳定
批次 ID 对应内容。

## 数据与兼容性

插件只提交本次 OneBot 返回的成员。批次没有出现某个历史成员，不表示该成员
退群；SocialDatabase 不会因此删除关系或清空最后已知资料。

本仓库的 `contracts/import-batch-v1.schema.json` 是开发和测试使用的 JSON v1
契约快照，权威说明由 SocialDatabase 的
[数据格式文档](https://github.com/tntexploding/SocialDatabase/blob/master/docs/data-format.md)
维护。插件运行时不导入或安装 SocialDatabase Python 包。

| 插件版本 | AstrBot | SocialDatabase 接口 |
| --- | --- | --- |
| 0.8.x | `>=4.17,<5` | JSON v1，服务端 `>=0.8.0` |

首次连接真实 AstrBot、OneBot 与服务端时，按 SocialDatabase `v0.8.0` 的
[联合调试清单](https://github.com/tntexploding/SocialDatabase/blob/v0.8.0/docs/joint-debugging.md)
验证热重载、离线队列、幂等导入和历史关系保留。

## 令牌轮换

1. 服务端同时接受新、旧令牌。
2. 在插件配置中换成新令牌并重载插件。
3. 执行 `/socialdb_flush`，确认 pending 归零。
4. 服务端撤销旧令牌。

如果顺序操作失误，401 只触发持久重试，不会丢弃批次。

## 开发

```bash
python -m venv .venv
python -m pip install -r requirements-dev.txt
python -m ruff format --check .
python -m ruff check .
python -m pytest
```

纯模块测试不要求启动 AstrBot；发布前仍应按照 AstrBot 官方开发文档，在真实
AstrBot 与实际 OneBot 实现中完成插件加载、重载及命令联调。

## License

[MIT](LICENSE)
