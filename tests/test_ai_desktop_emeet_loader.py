from pathlib import Path

import pytest

from ai_desktop_assistant.integrations.emeet_loader import EmeetImportError, ensure_emeet_importable, load_symbol


def test_emeet_loader_imports_from_custom_root(tmp_path: Path) -> None:
    pkg = tmp_path / "emeet_pixy"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "dummy.py").write_text("VALUE = 7\n", encoding="utf-8")

    ensure_emeet_importable(tmp_path)
    assert load_symbol("emeet_pixy.dummy", "VALUE", emeet_root=tmp_path) == 7


def test_emeet_loader_rejects_missing_root(tmp_path: Path) -> None:
    with pytest.raises(EmeetImportError):
        ensure_emeet_importable(tmp_path / "missing")
