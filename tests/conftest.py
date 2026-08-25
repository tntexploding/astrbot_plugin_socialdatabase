"""Load the repository root as its canonical AstrBot package name."""

import importlib.util
import sys
from pathlib import Path

PACKAGE_NAME = "astrbot_plugin_socialdatabase"
PLUGIN_ROOT = Path(__file__).resolve().parents[1]


def _load_plugin_package() -> None:
    if PACKAGE_NAME in sys.modules:
        return
    spec = importlib.util.spec_from_file_location(
        PACKAGE_NAME,
        PLUGIN_ROOT / "__init__.py",
        submodule_search_locations=[str(PLUGIN_ROOT)],
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("无法加载插件测试包")
    module = importlib.util.module_from_spec(spec)
    sys.modules[PACKAGE_NAME] = module
    spec.loader.exec_module(module)


_load_plugin_package()
