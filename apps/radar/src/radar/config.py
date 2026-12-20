from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml

ENV_VAR_PATTERN = re.compile(r"\$\{([A-Z0-9_]+)\}")


def _resolve_env(value: Any) -> Any:
    if isinstance(value, str):
        def _replace(match: re.Match[str]) -> str:
            var_name = match.group(1)
            return os.environ.get(var_name, "")
        return ENV_VAR_PATTERN.sub(_replace, value)
    if isinstance(value, list):
        return [_resolve_env(item) for item in value]
    if isinstance(value, dict):
        return {k: _resolve_env(v) for k, v in value.items()}
    return value


def load_sources_config(config_path: Path | None = None) -> dict[str, Any]:
    path = config_path or (Path(__file__).resolve().parents[2] / "sources.yaml")
    if not path.exists():
        raise FileNotFoundError(f"Radar sources config not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Invalid YAML root in {path}")
    return _resolve_env(raw)
