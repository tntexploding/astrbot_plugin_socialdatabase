"""Tests for the standalone AstrBot adapter without requiring AstrBot."""

import ast
import asyncio
import importlib
import json
import sys
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from types import ModuleType, SimpleNamespace

import pytest
from astrbot_plugin_socialdatabase.batch import create_group_batch
from astrbot_plugin_socialdatabase.queue_store import QueueStore
from astrbot_plugin_socialdatabase.settings import PluginSettings
from astrbot_plugin_socialdatabase.uploader import (
    QueueWorker,
    UploadClient,
)
from jsonschema import Draft202012Validator, FormatChecker

PLUGIN_DIR = Path(__file__).resolve().parents[1]
CONTRACT_PATH = PLUGIN_DIR / "contracts" / "import-batch-v1.schema.json"


def _install_astrbot_stubs(monkeypatch, data_path):
    """Install the minimum AstrBot surface needed to import plugin main."""

    class FakeStar:
        def __init__(self, context):
            self.context = context

    def handler_filter(*_args, **_kwargs):
        return lambda handler: handler

    fake_filter = SimpleNamespace(
        command=handler_filter,
        permission_type=handler_filter,
        platform_adapter_type=handler_filter,
        PermissionType=SimpleNamespace(ADMIN="admin"),
        PlatformAdapterType=SimpleNamespace(AIOCQHTTP="aiocqhttp"),
    )
    fake_logger = SimpleNamespace(
        info=lambda *_args, **_kwargs: None,
        warning=lambda *_args, **_kwargs: None,
        error=lambda *_args, **_kwargs: None,
        exception=lambda *_args, **_kwargs: None,
    )

    modules = {
        "astrbot": ModuleType("astrbot"),
        "astrbot.api": ModuleType("astrbot.api"),
        "astrbot.api.event": ModuleType("astrbot.api.event"),
        "astrbot.api.star": ModuleType("astrbot.api.star"),
        "astrbot.core": ModuleType("astrbot.core"),
        "astrbot.core.utils": ModuleType("astrbot.core.utils"),
        "astrbot.core.utils.astrbot_path": ModuleType(
            "astrbot.core.utils.astrbot_path"
        ),
    }
    for package_name in (
        "astrbot",
        "astrbot.api",
        "astrbot.core",
        "astrbot.core.utils",
    ):
        modules[package_name].__path__ = []

    modules["astrbot.api"].AstrBotConfig = dict
    modules["astrbot.api"].logger = fake_logger
    modules["astrbot.api.event"].AstrMessageEvent = object
    modules["astrbot.api.event"].filter = fake_filter
    modules["astrbot.api.star"].Context = object
    modules["astrbot.api.star"].Star = FakeStar
    modules["astrbot.core.utils.astrbot_path"].get_astrbot_data_path = lambda: str(
        data_path
    )

    for module_name, module in modules.items():
        monkeypatch.setitem(sys.modules, module_name, module)


def _payload():
    return {
        "schema_version": 1,
        "producer": "astrbot-test",
        "batch_id": "stable-plugin-batch-001",
        "source_name": "anonymous-plugin-fixture",
        "observed_at_utc": "2026-08-25T04:00:00Z",
        "records": [
            {
                "group_id": "group-1",
                "user_id": "user-1",
                "nickname": "Example",
            }
        ],
    }


def test_plugin_maps_onebot_group_to_json_v1_batch():
    payload, skipped = create_group_batch(
        group_id=12345,
        group_name="Example Group",
        members=[
            {
                "user_id": 67890,
                "nickname": "Example Member",
                "age": 20,
                "card_changeable": True,
                "title": {"invalid": "non-scalar"},
            },
            {"user_id": None, "nickname": "Skipped"},
        ],
        producer="astrbot-test",
        observed_at=datetime(2026, 8, 25, 12, 0, tzinfo=timezone.utc),
        batch_id="stable-plugin-batch-001",
    )

    schema = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    Draft202012Validator(
        schema,
        format_checker=FormatChecker(),
    ).validate(payload)

    assert skipped == 1
    assert payload["batch_id"] == "stable-plugin-batch-001"
    assert payload["records"] == [
        {
            "group_id": "12345",
            "user_id": "67890",
            "group_name": "Example Group",
            "nickname": "Example Member",
            "age": 20,
            "card_changeable": True,
        }
    ]
    assert payload["records"][0]["user_id"] == "67890"


def test_queue_survives_restart_and_preserves_batch_identity(tmp_path):
    payload = _payload()
    first_store = QueueStore(tmp_path / "plugin-data")
    queued = first_store.enqueue(payload)

    restarted_store = QueueStore(tmp_path / "plugin-data")
    restored = restarted_store.pending_items(
        now=datetime.now(timezone.utc) + timedelta(seconds=1)
    )

    assert len(restored) == 1
    assert restored[0].queue_id == queued.queue_id
    assert restored[0].payload == payload
    assert restored[0].payload["batch_id"] == payload["batch_id"]
    assert restarted_store.counts() == {"pending": 1, "rejected": 0}


def test_queue_retries_then_acknowledges_without_success_archive(
    tmp_path,
    monkeypatch,
):
    import astrbot_plugin_socialdatabase.queue_store as queue_module

    current = {"now": datetime(2026, 8, 25, tzinfo=timezone.utc)}
    monkeypatch.setattr(queue_module, "_utc_now", lambda: current["now"])
    store = QueueStore(tmp_path / "plugin-data")
    payload = _payload()
    store.enqueue(payload)
    responses = [(503, "temporarily unavailable"), (201, "created")]
    uploaded = []

    async def sender(endpoint, token, sent_payload, timeout, no_cache):
        uploaded.append((endpoint, token, sent_payload, timeout, no_cache))
        return responses.pop(0)

    settings = PluginSettings(
        api_token="plugin-test-token-0123456789",
        retry_interval_seconds=1,
    )
    worker = QueueWorker(
        store,
        UploadClient(settings, sender=sender),
        settings,
    )

    first = asyncio.run(worker.run_once())
    persisted = store.pending_items(now=current["now"] + timedelta(seconds=2))
    current["now"] += timedelta(seconds=2)
    second = asyncio.run(worker.run_once())

    assert first.retried == 1
    assert persisted[0].attempts == 1
    assert persisted[0].payload == payload
    assert second.sent == 1
    assert store.counts() == {"pending": 0, "rejected": 0}
    assert [entry[2]["batch_id"] for entry in uploaded] == [
        payload["batch_id"],
        payload["batch_id"],
    ]


def test_upload_status_classification_and_rejected_queue(tmp_path):
    statuses = [200, 400, 401, 409, 429, 500]

    async def sender(_endpoint, _token, _payload, _timeout, _no_cache):
        return statuses.pop(0), "response"

    settings = PluginSettings(api_token="plugin-test-token-0123456789")
    client = UploadClient(settings, sender=sender)

    async def classify():
        return [await client.send(_payload()) for _ in range(6)]

    results = asyncio.run(classify())

    assert [result.disposition for result in results] == [
        "success",
        "reject",
        "retry",
        "reject",
        "retry",
        "retry",
    ]

    async def conflict_sender(*_arguments):
        return 409, "batch conflict"

    store = QueueStore(tmp_path / "plugin-data")
    store.enqueue(_payload())
    worker = QueueWorker(
        store,
        UploadClient(settings, sender=conflict_sender),
        settings,
    )
    cycle = asyncio.run(worker.run_once())

    assert cycle.rejected == 1
    assert store.counts() == {"pending": 0, "rejected": 1}


def test_missing_token_keeps_batch_retryable():
    called = False

    async def sender(*_arguments):
        nonlocal called
        called = True
        return 201, "created"

    client = UploadClient(PluginSettings(), sender=sender)
    result = asyncio.run(client.send(_payload()))

    assert result.disposition == "retry"
    assert result.status_code is None
    assert called is False


def test_queue_quarantines_malformed_entry(tmp_path):
    store = QueueStore(tmp_path / "plugin-data")
    (store.pending_dir / "broken.json").write_text("not-json", encoding="utf-8")

    assert store.pending_items() == []
    assert store.counts() == {"pending": 0, "rejected": 1}


def test_plugin_initialize_starts_queue_worker_once(tmp_path, monkeypatch):
    _install_astrbot_stubs(monkeypatch, tmp_path / "astrbot-data")
    module_name = "astrbot_plugin_socialdatabase.main"
    sys.modules.pop(module_name, None)
    plugin_module = importlib.import_module(module_name)
    starts = 0

    async def exercise():
        nonlocal starts
        plugin = plugin_module.Main(object(), {})
        started = asyncio.Event()
        release = asyncio.Event()

        async def run_forever():
            nonlocal starts
            starts += 1
            started.set()
            await release.wait()

        monkeypatch.setattr(plugin.worker, "run_forever", run_forever)
        await plugin.initialize()
        first_task = plugin._worker_task
        await started.wait()
        await plugin.initialize()

        assert plugin._worker_task is first_task
        release.set()
        await first_task

    try:
        asyncio.run(exercise())
    finally:
        sys.modules.pop(module_name, None)

    assert starts == 1


def test_admin_collection_commands_stop_event_and_fail_closed(
    tmp_path,
    monkeypatch,
):
    _install_astrbot_stubs(monkeypatch, tmp_path / "astrbot-data")
    module_name = "astrbot_plugin_socialdatabase.main"
    sys.modules.pop(module_name, None)
    plugin_module = importlib.import_module(module_name)

    class FakeEvent:
        def __init__(self, group_id):
            self.group_id = group_id
            self.stop_calls = 0

        def stop_event(self):
            self.stop_calls += 1

        def get_group_id(self):
            return self.group_id

        def plain_result(self, message):
            return message

    async def collect_results(handler):
        return [result async for result in handler]

    plugin = plugin_module.Main(
        object(),
        {
            "allowed_group_ids": ["allowed-group"],
            "collect_all_enabled": False,
        },
    )
    current_event = FakeEvent("blocked-group")
    all_event = FakeEvent(None)

    try:
        current_results = asyncio.run(
            collect_results(plugin.collect_current_group(current_event))
        )
        all_results = asyncio.run(
            collect_results(plugin.collect_all_groups(all_event))
        )
        with pytest.raises(PermissionError, match="allowed_group_ids"):
            asyncio.run(
                plugin._collect_group(object(), "blocked-group")
            )
    finally:
        sys.modules.pop(module_name, None)

    assert current_event.stop_calls == 1
    assert all_event.stop_calls == 1
    assert current_results == ["当前群不在 SocialDatabase 采集白名单中。"]
    assert all_results == ["批量采集已关闭。"]


def test_worker_survives_python_310_asyncio_timeout(tmp_path, monkeypatch):
    import astrbot_plugin_socialdatabase.uploader as uploader_module

    class LegacyAsyncioTimeoutError(Exception):
        pass

    wait_calls = 0
    worker_holder = {}

    async def legacy_wait_for(awaitable, timeout):
        nonlocal wait_calls
        del timeout
        wait_calls += 1
        awaitable.close()
        if wait_calls == 1:
            raise LegacyAsyncioTimeoutError
        worker_holder["worker"].stop()

    async def exercise():
        settings = PluginSettings(retry_interval_seconds=1)
        worker = QueueWorker(
            QueueStore(tmp_path / "plugin-data"),
            UploadClient(settings),
            settings,
        )
        worker_holder["worker"] = worker
        await worker.run_forever()

    monkeypatch.setattr(
        uploader_module.asyncio,
        "TimeoutError",
        LegacyAsyncioTimeoutError,
    )
    monkeypatch.setattr(uploader_module.asyncio, "wait_for", legacy_wait_for)

    asyncio.run(exercise())

    assert wait_calls == 2


def test_plugin_distribution_contract_is_self_contained():
    schema = json.loads((PLUGIN_DIR / "_conf_schema.json").read_text("utf-8"))
    metadata = (PLUGIN_DIR / "metadata.yaml").read_text("utf-8")
    requirements = (PLUGIN_DIR / "requirements.txt").read_text("utf-8")
    source = (PLUGIN_DIR / "main.py").read_text("utf-8")

    ast.parse(source)
    assert set(schema) == {
        "server_url",
        "api_token",
        "allowed_group_ids",
        "collect_all_enabled",
        "producer",
        "request_timeout_seconds",
        "retry_interval_seconds",
        "max_attempts_per_cycle",
        "no_cache",
    }
    assert "name: astrbot_plugin_socialdatabase" in metadata
    assert "version: 0.8.3" in metadata
    assert (
        "repo: https://github.com/tntexploding/astrbot_plugin_socialdatabase"
        in metadata
    )
    assert "  - aiocqhttp" in metadata
    assert requirements.strip() == "aiohttp>=3.10,<4.0"

    for path in PLUGIN_DIR.glob("*.py"):
        module_source = path.read_text(encoding="utf-8")
        ast.parse(module_source)
        assert "from social_database" not in module_source
        assert "import social_database" not in module_source


def test_real_http_client_posts_json_contract_with_bearer_token():
    received = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers["Content-Length"])
            received.update(
                path=self.path,
                authorization=self.headers.get("Authorization"),
                content_type=self.headers.get("Content-Type"),
                payload=json.loads(self.rfile.read(length)),
            )
            self.send_response(201)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status":"imported"}')

        def log_message(self, _format, *_arguments):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    settings = PluginSettings(
        server_url=f"http://127.0.0.1:{server.server_port}",
        api_token="plugin-test-token-0123456789",
    )
    client = UploadClient(settings)

    async def send_and_close():
        try:
            return await client.send(_payload())
        finally:
            await client.close()

    try:
        result = asyncio.run(send_and_close())
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert result.disposition == "success"
    assert received == {
        "path": "/api/v1/imports/json",
        "authorization": "Bearer plugin-test-token-0123456789",
        "content_type": "application/json",
        "payload": _payload(),
    }


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"server_url": "ftp://example.test"}, "HTTP"),
        ({"api_token": "short"}, "16"),
        ({"retry_interval_seconds": 0}, "大于 0"),
    ],
)
def test_plugin_settings_reject_invalid_values(overrides, message):
    with pytest.raises(ValueError, match=message):
        PluginSettings(**overrides)


def test_plugin_settings_normalize_fail_closed_collection_controls():
    defaults = PluginSettings.from_mapping({})
    configured = PluginSettings.from_mapping(
        {
            "allowed_group_ids": [" 12345 ", 67890, ""],
            "collect_all_enabled": "true",
            "no_cache": "false",
        }
    )

    assert defaults.allowed_group_ids == frozenset()
    assert defaults.collect_all_enabled is False
    assert configured.allowed_group_ids == frozenset({"12345", "67890"})
    assert configured.collect_all_enabled is True
    assert configured.no_cache is False
