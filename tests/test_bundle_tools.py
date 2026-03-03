from __future__ import annotations

import json
from pathlib import Path
import shutil

import pytest

from qwen_omni_stack.bundle_tools import (
    build_cache_inventory,
    create_usable_bundle,
    purge_quarantine_sets,
    quarantine_unusable_models,
    verify_usable_bundle,
)


def _write_text(path: Path, content: str = "ok\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _make_minimal_repo(root: Path) -> None:
    _write_text(root / "README.md", "# test\n")
    _write_text(root / "pyproject.toml", "[project]\nname='test'\nversion='0.0.0'\n")
    _write_text(root / ".gitignore", ".venv/\n")
    _write_text(root / "src" / "qwen_omni_stack" / "__init__.py", "")
    _write_text(root / "scripts" / "start_stack.sh", "#!/usr/bin/env bash\n")
    _write_text(root / "configs" / "qwen3_omni_single_gpu_gb10_gptq4.yaml", "async_chunk: false\n")
    _write_text(root / "tests" / "test_smoke.py", "def test_ok():\n    assert True\n")
    _write_text(root / "skills" / "qwen3-omni-multimodal-client" / "SKILL.md", "---\nname: test\n---\n")
    _write_text(root / "skills" / "qwen3-omni-bundle-manager" / "SKILL.md", "---\nname: test2\n---\n")
    _write_text(root / "patches" / "vllm-omni" / "0001-local.patch", "diff --git a/a b/a\n")
    _write_text(root / "var" / "samples" / ".gitkeep", "")
    _write_text(root / "var" / "samples" / "sample.txt", "sample\n")


def _make_model_dirs(root: Path) -> None:
    cache_root = root / "var" / "models" / "huggingface" / "hub"
    for name in (
        "models--thomasip--Qwen3-Omni-30B-A3B-Instruct-GPTQ-4bit",
        "models--cyankiwi--Qwen3-Omni-30B-A3B-Instruct-AWQ-4bit",
        "models--cybermotaz--Qwen3-Omni-30B-A3B-Instruct-NVFP4",
        "models--Qwen--Qwen3-Omni-30B-A3B-Instruct",
    ):
        _write_text(cache_root / name / "weights.bin", name)
    _write_text(root / "var" / "models" / "nvfp4_compat" / "compat.txt", "compat\n")


@pytest.fixture()
def repo_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "repo"
    _make_minimal_repo(root)
    _make_model_dirs(root)
    monkeypatch.setenv("QWEN_OMNI_ROOT_DIR", str(root))
    monkeypatch.setattr("qwen_omni_stack.bundle_tools._detect_running_services", lambda: [])
    return root


def test_build_cache_inventory_marks_only_gptq4_as_keep(repo_root: Path) -> None:
    inventory = build_cache_inventory(repo_root)

    by_key = {entry["key"]: entry for entry in inventory["entries"]}
    assert by_key["gptq4"]["status"] == "keep"
    assert by_key["gptq4"]["exists"] is True
    assert by_key["awq4"]["status"] == "remove"
    assert by_key["nvfp4"]["status"] == "remove"
    assert by_key["bf16"]["status"] == "remove"
    assert by_key["nvfp4_compat"]["status"] == "remove"


def test_quarantine_unusable_models_dry_run_does_not_move_paths(repo_root: Path) -> None:
    result = quarantine_unusable_models(repo_root, apply=False, timestamp="20260303T000000Z")

    assert result.dry_run is True
    assert len(result.moved) == 4
    assert (repo_root / "var" / "models" / "huggingface" / "hub" / "models--cyankiwi--Qwen3-Omni-30B-A3B-Instruct-AWQ-4bit").exists()
    assert (repo_root / "var" / "trash" / "models" / "20260303T000000Z").exists() is False


def test_quarantine_and_purge_models(repo_root: Path) -> None:
    result = quarantine_unusable_models(repo_root, apply=True, timestamp="20260303T000000Z")
    trash_dir = repo_root / "var" / "trash" / "models" / "20260303T000000Z"

    assert result.dry_run is False
    assert trash_dir.exists()
    assert (trash_dir / "manifest.json").exists()
    assert not (repo_root / "var" / "models" / "huggingface" / "hub" / "models--cyankiwi--Qwen3-Omni-30B-A3B-Instruct-AWQ-4bit").exists()
    assert (repo_root / "var" / "models" / "huggingface" / "hub" / "models--thomasip--Qwen3-Omni-30B-A3B-Instruct-GPTQ-4bit").exists()

    purge_result = purge_quarantine_sets(repo_root, apply=True)
    assert purge_result["targets"]
    assert not trash_dir.exists()


def test_create_and_verify_usable_bundle(repo_root: Path) -> None:
    quarantine_unusable_models(repo_root, apply=True, timestamp="20260303T000000Z")
    bundle = create_usable_bundle(repo_root, timestamp="20260303T010101Z")

    archive_path = Path(bundle["archive_path"])
    assert archive_path.exists()
    assert Path(bundle["sha256_path"]).exists()
    assert Path(bundle["manifest_path"]).exists()

    verified = verify_usable_bundle(archive_path)
    assert verified["manifest"]["default_profile"] == "gptq4"
    assert verified["entry_count"] > 0

    listing = shutil.which("tar")
    assert listing is not None
