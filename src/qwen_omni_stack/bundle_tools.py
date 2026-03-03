from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
from typing import Any

from qwen_omni_stack.config import (
    DEFAULT_AWQ4_MODEL_NAME,
    DEFAULT_BF16_MODEL_NAME,
    DEFAULT_GPTQ4_MODEL_NAME,
    DEFAULT_NVFP4_MODEL_NAME,
    huggingface_hub_cache_root,
    load_settings,
)


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _path_size_bytes(path: Path) -> int:
    if path.is_symlink():
        return 0
    if path.is_file():
        return path.stat().st_size
    total = 0
    for child in path.rglob("*"):
        if child.is_file() and not child.is_symlink():
            total += child.stat().st_size
    return total


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_port_listening(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex((host, port)) == 0


def _detect_running_services() -> list[str]:
    issues: list[str] = []
    if _is_port_listening("127.0.0.1", 8091):
        issues.append("model_server:127.0.0.1:8091")
    if _is_port_listening("127.0.0.1", 8000):
        issues.append("api_server:127.0.0.1:8000")
    return issues


@dataclass(frozen=True, slots=True)
class CacheEntry:
    key: str
    model_name: str
    path: Path
    status: str


@dataclass(frozen=True, slots=True)
class QuarantineResult:
    timestamp: str
    trash_dir: Path
    moved: list[dict[str, Any]]
    skipped: list[dict[str, Any]]
    dry_run: bool


def model_cache_entries(root_dir: Path) -> list[CacheEntry]:
    cache_root = huggingface_hub_cache_root(root_dir)
    entries = [
        CacheEntry(
            key="gptq4",
            model_name=DEFAULT_GPTQ4_MODEL_NAME,
            path=cache_root / "models--thomasip--Qwen3-Omni-30B-A3B-Instruct-GPTQ-4bit",
            status="keep",
        ),
        CacheEntry(
            key="awq4",
            model_name=DEFAULT_AWQ4_MODEL_NAME,
            path=cache_root / "models--cyankiwi--Qwen3-Omni-30B-A3B-Instruct-AWQ-4bit",
            status="remove",
        ),
        CacheEntry(
            key="nvfp4",
            model_name=DEFAULT_NVFP4_MODEL_NAME,
            path=cache_root / "models--cybermotaz--Qwen3-Omni-30B-A3B-Instruct-NVFP4",
            status="remove",
        ),
        CacheEntry(
            key="bf16",
            model_name=DEFAULT_BF16_MODEL_NAME,
            path=cache_root / "models--Qwen--Qwen3-Omni-30B-A3B-Instruct",
            status="remove",
        ),
        CacheEntry(
            key="nvfp4_compat",
            model_name="local:nvfp4_compat",
            path=root_dir / "var" / "models" / "nvfp4_compat",
            status="remove",
        ),
    ]
    return entries


def build_cache_inventory(root_dir: Path) -> dict[str, Any]:
    inventory: list[dict[str, Any]] = []
    for entry in model_cache_entries(root_dir):
        inventory.append(
            {
                "key": entry.key,
                "model_name": entry.model_name,
                "path": str(entry.path),
                "exists": entry.path.exists(),
                "status": entry.status,
                "size_bytes": _path_size_bytes(entry.path) if entry.path.exists() else 0,
            }
        )
    return {"generated_at": utc_timestamp(), "entries": inventory}


def quarantine_unusable_models(root_dir: Path, *, apply: bool, timestamp: str | None = None) -> QuarantineResult:
    running = _detect_running_services()
    if running:
        joined = ", ".join(running)
        raise RuntimeError(f"Refusing to quarantine model caches while services are running: {joined}")

    ts = timestamp or utc_timestamp()
    trash_dir = root_dir / "var" / "trash" / "models" / ts
    moved: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    for entry in model_cache_entries(root_dir):
        if entry.status != "remove":
            continue
        if not entry.path.exists():
            skipped.append({"key": entry.key, "path": str(entry.path), "reason": "missing"})
            continue

        target = trash_dir / entry.path.name
        record = {
            "key": entry.key,
            "source": str(entry.path),
            "target": str(target),
            "size_bytes": _path_size_bytes(entry.path),
        }
        if apply:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(entry.path), str(target))
        moved.append(record)

    manifest = {
        "generated_at": utc_timestamp(),
        "operation": "quarantine_unusable_models",
        "dry_run": not apply,
        "timestamp": ts,
        "trash_dir": str(trash_dir),
        "moved": moved,
        "skipped": skipped,
    }
    if apply:
        trash_dir.mkdir(parents=True, exist_ok=True)
        (trash_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

    return QuarantineResult(timestamp=ts, trash_dir=trash_dir, moved=moved, skipped=skipped, dry_run=not apply)


def list_quarantine_sets(root_dir: Path) -> list[Path]:
    base = root_dir / "var" / "trash" / "models"
    if not base.is_dir():
        return []
    return sorted((path for path in base.iterdir() if path.is_dir()), key=lambda path: path.name)


def purge_quarantine_sets(root_dir: Path, *, apply: bool, names: list[str] | None = None) -> dict[str, Any]:
    sets = list_quarantine_sets(root_dir)
    allowed = set(names or [])
    targets = [path for path in sets if not allowed or path.name in allowed]
    records: list[dict[str, Any]] = []
    for path in targets:
        records.append({"path": str(path), "size_bytes": _path_size_bytes(path)})
        if apply:
            shutil.rmtree(path)
    return {
        "generated_at": utc_timestamp(),
        "dry_run": not apply,
        "targets": records,
    }


def usable_bundle_members(root_dir: Path) -> list[Path]:
    settings = load_settings()
    gptq_entry = next(entry for entry in model_cache_entries(root_dir) if entry.key == "gptq4")
    members = [
        root_dir / "README.md",
        root_dir / "pyproject.toml",
        root_dir / ".gitignore",
        root_dir / "src",
        root_dir / "scripts",
        root_dir / "configs",
        root_dir / "tests",
        root_dir / "skills",
        root_dir / "patches",
        root_dir / "var" / "samples",
        gptq_entry.path,
    ]
    return [path for path in members if path.exists()]


def create_usable_bundle(root_dir: Path, *, output_dir: Path | None = None, timestamp: str | None = None) -> dict[str, Any]:
    settings = load_settings()
    ts = timestamp or utc_timestamp()
    dist_dir = (output_dir or (root_dir / "dist")).resolve()
    dist_dir.mkdir(parents=True, exist_ok=True)

    archive_path = dist_dir / f"Qwen3-Omni-gptq4-usable-{ts}.tar.zst"
    sha_path = archive_path.with_suffix(archive_path.suffix + ".sha256")
    manifest_path = archive_path.with_suffix(archive_path.suffix + ".manifest.json")

    members = usable_bundle_members(root_dir)
    rel_members = [path.relative_to(root_dir) for path in members]

    tar_cmd = ["tar", "--zstd", "-cf", str(archive_path), "-C", str(root_dir), *[str(path) for path in rel_members]]
    subprocess.run(tar_cmd, check=True)

    sha_value = _sha256(archive_path)
    sha_path.write_text(f"{sha_value}  {archive_path.name}\n", encoding="utf-8")

    manifest = {
        "generated_at": utc_timestamp(),
        "default_profile": settings.model_profile,
        "default_model": settings.model_name,
        "archive_path": str(archive_path),
        "archive_sha256": sha_value,
        "included_paths": [str(path) for path in rel_members],
        "excluded_paths": [
            ".venv",
            ".vendor",
            "var/models/huggingface/hub/models--Qwen--Qwen3-Omni-30B-A3B-Instruct",
            "var/models/huggingface/hub/models--cyankiwi--Qwen3-Omni-30B-A3B-Instruct-AWQ-4bit",
            "var/models/huggingface/hub/models--cybermotaz--Qwen3-Omni-30B-A3B-Instruct-NVFP4",
            "var/models/nvfp4_compat",
            "var/logs",
            "var/pids",
            "var/outputs",
            "dist",
        ],
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    return {
        "archive_path": str(archive_path),
        "sha256_path": str(sha_path),
        "manifest_path": str(manifest_path),
        "archive_sha256": sha_value,
    }


def verify_usable_bundle(archive_path: Path) -> dict[str, Any]:
    sha_path = archive_path.with_suffix(archive_path.suffix + ".sha256")
    manifest_path = archive_path.with_suffix(archive_path.suffix + ".manifest.json")
    sha_line = sha_path.read_text(encoding="utf-8").strip()
    expected_sha = sha_line.split()[0]
    actual_sha = _sha256(archive_path)
    if actual_sha != expected_sha:
        raise RuntimeError(f"SHA256 mismatch for {archive_path}: expected {expected_sha}, got {actual_sha}")

    listing_output = subprocess.check_output(["tar", "--zstd", "-tf", str(archive_path)], text=True)
    listing = [line.strip() for line in listing_output.splitlines() if line.strip()]

    required = [
        "README.md",
        "scripts/start_stack.sh",
        "skills/qwen3-omni-multimodal-client/SKILL.md",
        "skills/qwen3-omni-bundle-manager/SKILL.md",
        "var/models/huggingface/hub/models--thomasip--Qwen3-Omni-30B-A3B-Instruct-GPTQ-4bit",
    ]
    missing = [item for item in required if not any(line == item or line.startswith(f"{item}/") for line in listing)]
    if missing:
        raise RuntimeError(f"Archive is missing required paths: {missing}")

    forbidden_prefixes = [
        "var/models/huggingface/hub/models--Qwen--Qwen3-Omni-30B-A3B-Instruct",
        "var/models/huggingface/hub/models--cyankiwi--Qwen3-Omni-30B-A3B-Instruct-AWQ-4bit",
        "var/models/huggingface/hub/models--cybermotaz--Qwen3-Omni-30B-A3B-Instruct-NVFP4",
        "var/models/nvfp4_compat",
        ".venv/",
        ".vendor/",
    ]
    found_forbidden = [
        prefix for prefix in forbidden_prefixes if any(line == prefix or line.startswith(f"{prefix}/") for line in listing)
    ]
    if found_forbidden:
        raise RuntimeError(f"Archive unexpectedly contains forbidden paths: {found_forbidden}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return {
        "archive_path": str(archive_path),
        "archive_sha256": actual_sha,
        "manifest": manifest,
        "entry_count": len(listing),
    }


def _repo_root_from_env() -> Path:
    return Path(os.getenv("QWEN_OMNI_ROOT_DIR", Path(__file__).resolve().parents[2])).resolve()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Bundle and model-cache maintenance helpers for Qwen3-Omni.")
    sub = parser.add_subparsers(dest="command", required=True)

    inventory = sub.add_parser("inventory")
    inventory.add_argument("--root-dir", default=None)

    quarantine = sub.add_parser("quarantine")
    quarantine.add_argument("--root-dir", default=None)
    quarantine.add_argument("--apply", action="store_true")

    purge = sub.add_parser("purge")
    purge.add_argument("--root-dir", default=None)
    purge.add_argument("--apply", action="store_true")
    purge.add_argument("names", nargs="*")

    bundle = sub.add_parser("bundle")
    bundle.add_argument("--root-dir", default=None)
    bundle.add_argument("--output-dir", default=None)

    verify = sub.add_parser("verify")
    verify.add_argument("archive_path")

    return parser


def main() -> None:
    parser = _parser()
    args = parser.parse_args()

    if args.command == "verify":
        result = verify_usable_bundle(Path(args.archive_path).resolve())
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return

    root_dir = Path(args.root_dir).resolve() if args.root_dir else _repo_root_from_env()

    if args.command == "inventory":
        print(json.dumps(build_cache_inventory(root_dir), indent=2, ensure_ascii=True))
        return
    if args.command == "quarantine":
        result = quarantine_unusable_models(root_dir, apply=args.apply)
        print(
            json.dumps(
                {
                    "generated_at": utc_timestamp(),
                    "dry_run": result.dry_run,
                    "timestamp": result.timestamp,
                    "trash_dir": str(result.trash_dir),
                    "moved": result.moved,
                    "skipped": result.skipped,
                },
                indent=2,
                ensure_ascii=True,
            )
        )
        return
    if args.command == "purge":
        print(json.dumps(purge_quarantine_sets(root_dir, apply=args.apply, names=args.names), indent=2, ensure_ascii=True))
        return
    if args.command == "bundle":
        output_dir = Path(args.output_dir).resolve() if args.output_dir else None
        print(json.dumps(create_usable_bundle(root_dir, output_dir=output_dir), indent=2, ensure_ascii=True))
        return

    raise SystemExit(f"Unsupported command: {args.command}")


if __name__ == "__main__":
    main()
