"""Checks for AstrBot marketplace distribution metadata and assets."""

import ast
import re
import struct
import subprocess
import zipfile
from pathlib import Path

import yaml

PLUGIN_DIR = Path(__file__).resolve().parents[1]
PLUGIN_NAME = "astrbot_plugin_socialdatabase"
PLUGIN_AUTHOR = "tntexploding"
PLUGIN_VERSION = "0.8.2"
PLUGIN_REPO = "https://github.com/tntexploding/astrbot_plugin_socialdatabase"
MAX_ARCHIVE_BYTES = 16 * 1024 * 1024
FORBIDDEN_PARTS = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "node_modules",
    "venv",
}


def _metadata():
    return yaml.safe_load((PLUGIN_DIR / "metadata.yaml").read_text("utf-8"))


def _package_version():
    tree = ast.parse((PLUGIN_DIR / "__init__.py").read_text("utf-8"))
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "__version__"
                for target in node.targets
            )
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            return node.value.value
    raise AssertionError("__init__.py 未定义字符串 __version__")


def _repository_files():
    completed = subprocess.run(
        [
            "git",
            "-c",
            f"safe.directory={PLUGIN_DIR.as_posix()}",
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "-z",
        ],
        cwd=PLUGIN_DIR,
        check=True,
        capture_output=True,
    )
    return [
        Path(item.decode("utf-8")) for item in completed.stdout.split(b"\0") if item
    ]


def test_marketplace_metadata_matches_stable_plugin_identity():
    metadata = _metadata()

    assert metadata["author"] == PLUGIN_AUTHOR
    assert metadata["name"] == PLUGIN_NAME
    assert f"{metadata['author']}/{metadata['name']}" == (
        "tntexploding/astrbot_plugin_socialdatabase"
    )
    assert metadata["version"] == PLUGIN_VERSION == _package_version()
    assert re.fullmatch(
        r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)",
        PLUGIN_VERSION,
    )
    assert metadata["repo"] == PLUGIN_REPO
    assert metadata["display_name"].strip()
    assert metadata["short_desc"].strip()
    assert metadata["desc"].strip()
    assert metadata["astrbot_version"] == ">=4.17,<5"
    assert metadata["support_platforms"] == ["aiocqhttp"]
    assert metadata["tags"] and all(
        isinstance(tag, str) and tag.strip() for tag in metadata["tags"]
    )
    assert metadata["social_link"].startswith("https://")


def test_marketplace_logo_is_square_rgba_png():
    logo = (PLUGIN_DIR / "logo.png").read_bytes()

    assert logo.startswith(b"\x89PNG\r\n\x1a\n")
    width, height = struct.unpack(">II", logo[16:24])
    assert width == height
    assert width >= 256
    assert logo[24] == 8
    assert logo[25] == 6


def test_repository_distribution_stays_small_and_clean(tmp_path):
    files = _repository_files()
    archive_path = tmp_path / "plugin-distribution.zip"

    assert {
        Path("main.py"),
        Path("metadata.yaml"),
        Path("requirements.txt"),
        Path("_conf_schema.json"),
        Path("logo.png"),
    } <= set(files)
    assert not [
        path
        for path in files
        if FORBIDDEN_PARTS.intersection(path.parts) or path.suffix == ".pyc"
    ]

    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for relative_path in files:
            archive.write(PLUGIN_DIR / relative_path, relative_path.as_posix())

    assert archive_path.stat().st_size <= MAX_ARCHIVE_BYTES
