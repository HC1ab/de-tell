"""config/*.yaml 읽기. 임계값·범위 같은 숫자는 코드에 두지 않고 여기서 읽는다 (CONTRIBUTING '설정값')."""

from __future__ import annotations

from functools import cache
from pathlib import Path

import yaml

from common.settings import get_settings


@cache
def load_yaml(name: str, config_dir: Path | None = None) -> dict:
    """config_dir/name 을 읽는다. 예: load_yaml("style.yaml")"""
    path = (config_dir or get_settings().config_dir) / name
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}
