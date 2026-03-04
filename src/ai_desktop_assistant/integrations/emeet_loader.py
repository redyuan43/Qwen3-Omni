from __future__ import annotations

from pathlib import Path
import importlib
import sys


class EmeetImportError(RuntimeError):
    pass


def ensure_emeet_importable(emeet_root: Path) -> Path:
    if not emeet_root.exists():
        raise EmeetImportError(f"EMEET repo not found: {emeet_root}")
    root_str = str(emeet_root)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)
    try:
        importlib.import_module("emeet_pixy")
    except Exception as exc:  # pragma: no cover - surfaced in tests by monkeypatch
        raise EmeetImportError(f"Failed to import emeet_pixy from {emeet_root}: {exc}") from exc
    return emeet_root


def load_symbol(module_name: str, symbol_name: str, *, emeet_root: Path):
    ensure_emeet_importable(emeet_root)
    module = importlib.import_module(module_name)
    try:
        return getattr(module, symbol_name)
    except AttributeError as exc:
        raise EmeetImportError(f"Missing symbol {symbol_name!r} in module {module_name!r}") from exc
