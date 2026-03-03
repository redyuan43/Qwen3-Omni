from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import os


DEFAULT_BF16_MODEL_NAME = "Qwen/Qwen3-Omni-30B-A3B-Instruct"
DEFAULT_AWQ4_MODEL_NAME = "cyankiwi/Qwen3-Omni-30B-A3B-Instruct-AWQ-4bit"
DEFAULT_GPTQ4_MODEL_NAME = "thomasip/Qwen3-Omni-30B-A3B-Instruct-GPTQ-4bit"
DEFAULT_NVFP4_MODEL_NAME = "cybermotaz/Qwen3-Omni-30B-A3B-Instruct-NVFP4"
DEFAULT_MODEL_PROFILE = "gptq4"
MODEL_NAME_BY_PROFILE = {
    "awq4": DEFAULT_AWQ4_MODEL_NAME,
    "bf16": DEFAULT_BF16_MODEL_NAME,
    "gptq4": DEFAULT_GPTQ4_MODEL_NAME,
    "nvfp4": DEFAULT_NVFP4_MODEL_NAME,
}
STAGE_CONFIG_BY_PROFILE = {
    "awq4": "qwen3_omni_single_gpu_gb10_awq4.yaml",
    "bf16": "qwen3_omni_single_gpu_gb10_bf16.yaml",
    "gptq4": "qwen3_omni_single_gpu_gb10_gptq4.yaml",
    "nvfp4": "qwen3_omni_single_gpu_gb10_nvfp4.yaml",
}
VALID_MODEL_PROFILES = frozenset(MODEL_NAME_BY_PROFILE)
DEFAULT_UPSTREAM_BASE_URL = "http://127.0.0.1:8091/v1"
DEFAULT_WRAPPER_HOST = "127.0.0.1"
DEFAULT_WRAPPER_PORT = 8000
DEFAULT_REQUEST_TIMEOUT_SECONDS = 600.0
DEFAULT_MAX_TOKENS = 128


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def huggingface_hub_cache_root(root_dir: Path | None = None) -> Path:
    for env_name in ("QWEN_OMNI_MODEL_CACHE_DIR", "HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE"):
        value = os.getenv(env_name)
        if value:
            return Path(value).expanduser().resolve()

    hf_home = os.getenv("HF_HOME")
    if hf_home:
        return Path(hf_home).expanduser().resolve() / "hub"

    base_root = root_dir
    if base_root is None:
        base_root = Path(os.getenv("QWEN_OMNI_ROOT_DIR", repo_root())).resolve()
    return (base_root / "var" / "models" / "huggingface" / "hub").resolve()


def huggingface_home_dir(root_dir: Path | None = None) -> Path:
    hf_home = os.getenv("HF_HOME")
    if hf_home:
        return Path(hf_home).expanduser().resolve()
    return huggingface_hub_cache_root(root_dir).parent


def _is_local_model_path(model_name: str) -> bool:
    expanded = Path(model_name).expanduser()
    return expanded.is_absolute() or model_name.startswith(".") or expanded.exists()


def huggingface_cache_dir(model_name: str, root_dir: Path | None = None) -> Path:
    repo_id = model_name.replace("/", "--")
    return huggingface_hub_cache_root(root_dir) / f"models--{repo_id}"


def resolve_huggingface_snapshot_path(model_name: str, root_dir: Path | None = None) -> Path | None:
    cache_dir = huggingface_cache_dir(model_name, root_dir=root_dir)
    if not cache_dir.exists():
        return None

    refs_main = cache_dir / "refs" / "main"
    if refs_main.is_file():
        snapshot_ref = refs_main.read_text(encoding="utf-8").strip()
        if snapshot_ref:
            snapshot_dir = cache_dir / "snapshots" / snapshot_ref
            if snapshot_dir.is_dir():
                return snapshot_dir

    snapshots_dir = cache_dir / "snapshots"
    if not snapshots_dir.is_dir():
        return None

    candidates = sorted(
        (path for path in snapshots_dir.iterdir() if path.is_dir()),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    return candidates[0] if candidates else None


def _symlink_or_copy_file(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() or destination.is_symlink():
        if destination.is_symlink() and destination.resolve() == source.resolve():
            return
        destination.unlink()
    destination.symlink_to(source)


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _build_nvfp4_root_config(snapshot_path: Path, root_dir: Path) -> dict:
    thinker_config = _load_json(snapshot_path / "thinker" / "config.json")
    talker_config = _load_json(snapshot_path / "talker" / "config.json")
    code2wav_config = _load_json(snapshot_path / "code2wav" / "config.json")

    template_path = resolve_huggingface_snapshot_path(DEFAULT_BF16_MODEL_NAME, root_dir=root_dir)
    if template_path is not None and (template_path / "config.json").is_file():
        root_config = _load_json(template_path / "config.json")
    else:
        # Fallback for environments without the official BF16 config cached locally.
        root_config = {
            "architectures": ["Qwen3OmniMoeForConditionalGeneration"],
            "assistant_token_id": 77091,
            "dtype": thinker_config.get("dtype", "bfloat16"),
            "enable_audio_output": True,
            "im_end_token_id": 151645,
            "im_start_token_id": 151644,
            "model_type": "qwen3_omni_moe",
            "system_token_id": 8948,
            "tts_bos_token_id": 151672,
            "tts_eos_token_id": 151673,
            "tts_pad_token_id": 151671,
        }

    root_config["architectures"] = ["Qwen3OmniMoeForConditionalGeneration"]
    root_config["model_type"] = "qwen3_omni_moe"
    root_config["dtype"] = thinker_config.get("dtype", root_config.get("dtype", "bfloat16"))
    root_config["thinker_config"] = thinker_config
    root_config["talker_config"] = talker_config
    root_config["code2wav_config"] = code2wav_config
    return root_config


def build_nvfp4_compat_snapshot(root_dir: Path, snapshot_path: Path) -> Path:
    compat_root = root_dir / "var" / "models" / "nvfp4_compat" / snapshot_path.name
    compat_root.mkdir(parents=True, exist_ok=True)
    root_config = _build_nvfp4_root_config(snapshot_path, root_dir)

    shared_root_files: list[Path] = []
    for entry in snapshot_path.iterdir():
        if entry.name in {"thinker", "talker", "code2wav"}:
            continue
        _symlink_or_copy_file(entry, compat_root / entry.name)
        if entry.is_file():
            shared_root_files.append(entry)

    stage_model_types = {
        "thinker": "qwen3_omni_moe_thinker",
        "talker": "qwen3_omni_moe_talker",
        "code2wav": "qwen3_omni_moe_code2wav",
    }
    for stage_name, model_type in stage_model_types.items():
        source_dir = snapshot_path / stage_name
        target_dir = compat_root / stage_name
        target_dir.mkdir(parents=True, exist_ok=True)
        for entry in source_dir.iterdir():
            if entry.name == "config.json":
                continue
            _symlink_or_copy_file(entry, target_dir / entry.name)
        for shared_file in shared_root_files:
            if shared_file.name == "README.md":
                continue
            _symlink_or_copy_file(shared_file, target_dir / shared_file.name)
        _write_json(target_dir / "config.json", root_config)

    _write_json(compat_root / "config.json", root_config)
    return compat_root


@dataclass(frozen=True, slots=True)
class Settings:
    root_dir: Path
    model_profile: str
    model_name: str
    upstream_base_url: str
    wrapper_host: str
    wrapper_port: int
    request_timeout_seconds: float
    default_max_tokens: int
    stage_config_override: Path | None = None

    @property
    def configs_dir(self) -> Path:
        return self.root_dir / "configs"

    @property
    def logs_dir(self) -> Path:
        return self.root_dir / "var" / "logs"

    @property
    def pids_dir(self) -> Path:
        return self.root_dir / "var" / "pids"

    @property
    def outputs_dir(self) -> Path:
        return self.root_dir / "var" / "outputs"

    @property
    def samples_dir(self) -> Path:
        return self.root_dir / "var" / "samples"

    @property
    def models_dir(self) -> Path:
        return self.root_dir / "var" / "models"

    @property
    def huggingface_home_dir(self) -> Path:
        return huggingface_home_dir(self.root_dir)

    @property
    def huggingface_hub_cache_dir(self) -> Path:
        return huggingface_hub_cache_root(self.root_dir)

    @property
    def stage_config_path(self) -> Path:
        if self.stage_config_override is not None:
            path = self.stage_config_override.expanduser()
            if not path.is_absolute():
                path = (self.root_dir / path).resolve()
            return path
        return self.configs_dir / STAGE_CONFIG_BY_PROFILE[self.model_profile]

    @property
    def runtime_model_source(self) -> str:
        if self.model_profile != "nvfp4":
            return self.model_name
        if _is_local_model_path(self.model_name):
            snapshot_path = Path(self.model_name).expanduser().resolve()
        else:
            snapshot_path = resolve_huggingface_snapshot_path(self.model_name, root_dir=self.root_dir)
            if snapshot_path is None:
                raise FileNotFoundError(
                    "NVFP4 profile requires a local Hugging Face snapshot. "
                    f"Model {self.model_name!r} is not cached yet under "
                    f"{huggingface_cache_dir(self.model_name, root_dir=self.root_dir)}"
                )
        return str(build_nvfp4_compat_snapshot(self.root_dir, snapshot_path))

    @property
    def wrapper_base_url(self) -> str:
        return f"http://{self.wrapper_host}:{self.wrapper_port}"

    @property
    def upstream_chat_url(self) -> str:
        return f"{self.upstream_base_url}/chat/completions"

    @property
    def upstream_models_url(self) -> str:
        return f"{self.upstream_base_url}/models"

    def ensure_runtime_dirs(self) -> None:
        for directory in (
            self.logs_dir,
            self.pids_dir,
            self.outputs_dir,
            self.samples_dir,
            self.models_dir,
            self.huggingface_home_dir,
            self.huggingface_hub_cache_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


def load_settings() -> Settings:
    root_dir = Path(os.getenv("QWEN_OMNI_ROOT_DIR", repo_root())).resolve()
    upstream_base_url = os.getenv("QWEN_OMNI_UPSTREAM_BASE_URL", DEFAULT_UPSTREAM_BASE_URL).rstrip("/")
    wrapper_host = os.getenv("QWEN_OMNI_WRAPPER_HOST", DEFAULT_WRAPPER_HOST)
    wrapper_port = int(os.getenv("QWEN_OMNI_WRAPPER_PORT", str(DEFAULT_WRAPPER_PORT)))
    model_profile = os.getenv("QWEN_OMNI_MODEL_PROFILE", DEFAULT_MODEL_PROFILE).strip().lower()
    if model_profile not in VALID_MODEL_PROFILES:
        raise ValueError(
            f"Unsupported QWEN_OMNI_MODEL_PROFILE {model_profile!r}; expected one of {sorted(VALID_MODEL_PROFILES)}"
        )
    stage_config_override = os.getenv("QWEN_OMNI_STAGE_CONFIG")
    settings = Settings(
        root_dir=root_dir,
        model_profile=model_profile,
        model_name=os.getenv("QWEN_OMNI_MODEL_NAME", MODEL_NAME_BY_PROFILE[model_profile]),
        upstream_base_url=upstream_base_url,
        wrapper_host=wrapper_host,
        wrapper_port=wrapper_port,
        request_timeout_seconds=float(
            os.getenv("QWEN_OMNI_REQUEST_TIMEOUT_SECONDS", str(DEFAULT_REQUEST_TIMEOUT_SECONDS))
        ),
        default_max_tokens=int(os.getenv("QWEN_OMNI_DEFAULT_MAX_TOKENS", str(DEFAULT_MAX_TOKENS))),
        stage_config_override=Path(stage_config_override) if stage_config_override else None,
    )
    settings.ensure_runtime_dirs()
    return settings
