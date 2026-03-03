#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="$ROOT_DIR/.venv"
VLLM_OMNI_DIR="$ROOT_DIR/.vendor/vllm-omni"
VLLM_OMNI_REQUIREMENTS_DIR="$VLLM_OMNI_DIR/requirements"
VLLM_OMNI_BASE_COMMIT="${VLLM_OMNI_BASE_COMMIT:-3d9fa8d53f1e79cfcd28b83581e92e566880e429}"
RUNTIME_ENV_FILE="$ROOT_DIR/var/runtime.env"
CONSTRAINTS_FILE="$ROOT_DIR/var/bootstrap-constraints.txt"
PYTHON_BIN="${PYTHON_BIN:-python3}"
RECREATE_VENV="${RECREATE_VENV:-0}"
TORCH_INDEX_URL="${TORCH_INDEX_URL:-https://download.pytorch.org/whl/cu130}"
TORCH_VERSION="${TORCH_VERSION:-2.9.1+cu130}"
TORCHVISION_VERSION="${TORCHVISION_VERSION:-0.24.1}"
TORCHAUDIO_VERSION="${TORCHAUDIO_VERSION:-2.9.1}"
VLLM_WHEEL_URL="${VLLM_WHEEL_URL:-https://github.com/vllm-project/vllm/releases/download/v0.16.0/vllm-0.16.0+cu130-cp38-abi3-manylinux_2_35_aarch64.whl}"

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "Python interpreter not found: $PYTHON_BIN" >&2
  exit 1
fi

if [[ "$RECREATE_VENV" == "1" && -d "$VENV_DIR" ]]; then
  rm -rf "$VENV_DIR"
fi

"$PYTHON_BIN" -m venv "$VENV_DIR"
source "$VENV_DIR/bin/activate"

MODEL_SETTINGS="$("$VENV_DIR/bin/python" - <<'PY'
from qwen_omni_stack.config import load_settings

settings = load_settings()
print(settings.model_profile)
print(settings.model_name)
print(settings.stage_config_path)
print(settings.huggingface_home_dir)
print(settings.huggingface_hub_cache_dir)
PY
)"
mapfile -t MODEL_SETTINGS <<< "$MODEL_SETTINGS"
MODEL_PROFILE="${MODEL_SETTINGS[0]}"
MODEL_NAME="${MODEL_SETTINGS[1]}"
STAGE_CONFIG_PATH="${MODEL_SETTINGS[2]}"
HF_HOME_DIR="${MODEL_SETTINGS[3]}"
HF_HUB_CACHE_DIR="${MODEL_SETTINGS[4]}"
mkdir -p "$HF_HUB_CACHE_DIR"
export HF_HOME="$HF_HOME_DIR"
export HF_HUB_CACHE="$HF_HUB_CACHE_DIR"
export HUGGINGFACE_HUB_CACHE="$HF_HUB_CACHE_DIR"

mkdir -p "$(dirname "$RUNTIME_ENV_FILE")"
cat > "$CONSTRAINTS_FILE" <<EOF
setuptools>=77.0.3,<81.0.0
torch==${TORCH_VERSION}
torchvision==${TORCHVISION_VERSION}
torchaudio==${TORCHAUDIO_VERSION}
numba==0.61.2
llvmlite==0.44.0
transformers>=4.56.0,<5
EOF

python -m pip install --upgrade "pip<27" "setuptools>=77.0.3,<81.0.0" wheel
python -m pip install \
  "torch==${TORCH_VERSION}" \
  "torchvision==${TORCHVISION_VERSION}" \
  "torchaudio==${TORCHAUDIO_VERSION}" \
  --index-url "$TORCH_INDEX_URL"
python -m pip install "$VLLM_WHEEL_URL"
python -m pip install -e "$ROOT_DIR"

echo "Bootstrap target model profile: $MODEL_PROFILE"
echo "Bootstrap default model: $MODEL_NAME"
echo "Bootstrap stage config: $STAGE_CONFIG_PATH"
echo "Bootstrap HF_HOME: $HF_HOME"
echo "Bootstrap HF_HUB_CACHE: $HF_HUB_CACHE"

CUDA_LIB_PATHS="$(python - <<'PY'
from pathlib import Path
import torch

root = Path(torch.__file__).resolve().parent
candidates = [
    root / "lib",
    root.parent / "nvidia" / "cu13" / "lib",
    root.parent / "nvidia" / "cublas" / "lib",
    root.parent / "nvidia" / "cudnn" / "lib",
]
existing = [str(path) for path in candidates if path.is_dir()]
print(":".join(existing))
PY
)"

if [[ -n "$CUDA_LIB_PATHS" ]]; then
  export LD_LIBRARY_PATH="$CUDA_LIB_PATHS${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi

TRITON_PTXAS_PATH="${TRITON_PTXAS_PATH:-}"
if [[ -z "$TRITON_PTXAS_PATH" ]] && command -v ptxas >/dev/null 2>&1; then
  TRITON_PTXAS_PATH="$(command -v ptxas)"
fi
if [[ -n "$TRITON_PTXAS_PATH" ]]; then
  export TRITON_PTXAS_PATH
fi

mkdir -p "$(dirname "$RUNTIME_ENV_FILE")"
{
  echo "export QWEN_OMNI_ROOT_DIR=\"$ROOT_DIR\""
  echo "export LD_LIBRARY_PATH=\"$LD_LIBRARY_PATH\""
  echo "export HF_HOME=\"$HF_HOME\""
  echo "export HF_HUB_CACHE=\"$HF_HUB_CACHE\""
  echo "export HUGGINGFACE_HUB_CACHE=\"$HUGGINGFACE_HUB_CACHE\""
  if [[ -n "$TRITON_PTXAS_PATH" ]]; then
    echo "export TRITON_PTXAS_PATH=\"$TRITON_PTXAS_PATH\""
  fi
} > "$RUNTIME_ENV_FILE"

python - <<'PY'
import importlib.util
import pathlib
import re
import subprocess

import torch
import vllm
from triton.backends.nvidia.compiler import get_ptxas

print(f"Pre-install torch version: {torch.__version__}")
print(f"Pre-install torch cuda: {torch.version.cuda}")
print(f"Pre-install torch path: {torch.__file__}")
print(f"Pre-install vLLM version: {vllm.__version__}")
print(f"Pre-install vLLM path: {vllm.__file__}")
print(f"Pre-install Triton ptxas: {get_ptxas().path} ({get_ptxas().version})")

if torch.version.cuda is None:
    raise SystemExit(
        "The active Python environment only sees CPU torch. "
        "This bootstrap script expects a CUDA-enabled system torch to be visible."
    )

spec = importlib.util.find_spec("vllm._C")
if spec is None or spec.origin is None:
    raise SystemExit("System vLLM is installed but vllm._C was not found.")

so_path = pathlib.Path(spec.origin)
readelf_output = subprocess.check_output(["readelf", "-d", str(so_path)], text=True)
needed = re.findall(r"Shared library: \[(.*?)\]", readelf_output)
cuda_need = next((item for item in needed if item.startswith("libcudart.so.")), None)
print(f"System vLLM extension path: {so_path}")
print(f"System vLLM CUDA runtime dependency: {cuda_need}")

if cuda_need is not None:
    need_major = cuda_need.rsplit(".", 1)[-1]
    torch_major = str(torch.version.cuda).split(".", 1)[0]
    if need_major != torch_major:
        raise SystemExit(
            "System vLLM CUDA ABI mismatch detected: "
            f"vllm._C needs {cuda_need}, but active torch provides CUDA {torch.version.cuda}."
        )

try:
    import vllm._C  # noqa: F401
except Exception as exc:  # pragma: no cover - shell probe
    raise SystemExit(f"vLLM native extension import failed before vLLM-Omni install: {exc}")
PY

mkdir -p "$(dirname "$VLLM_OMNI_DIR")"
if [[ ! -d "$VLLM_OMNI_DIR/.git" ]]; then
  git clone --depth 1 https://github.com/vllm-project/vllm-omni.git "$VLLM_OMNI_DIR"
  git -C "$VLLM_OMNI_DIR" fetch --depth 1 origin "$VLLM_OMNI_BASE_COMMIT"
  git -C "$VLLM_OMNI_DIR" checkout "$VLLM_OMNI_BASE_COMMIT"
fi
"$ROOT_DIR/scripts/apply_vllm_omni_patches.sh"
PIP_CONSTRAINT="$CONSTRAINTS_FILE" python -m pip install -r "$VLLM_OMNI_REQUIREMENTS_DIR/common.txt"
python -m pip install "onnxruntime>=1.23.2"
python -m pip install -e "$VLLM_OMNI_DIR" --no-deps

python - <<'PY'
import importlib.util
import pathlib
import re
import subprocess
import torch
from triton.backends.nvidia.compiler import get_ptxas

props = torch.cuda.get_device_properties(0)
print(f"Detected GPU: {props.name} (sm_{props.major}{props.minor})")
print(f"GPU memory: {props.total_memory / 1024**3:.2f} GiB")
print(f"Active torch build: {torch.__version__}")
print(f"Active torch CUDA runtime: {torch.version.cuda}")
print(f"Active torch path: {torch.__file__}")
print(f"Active Triton ptxas: {get_ptxas().path} ({get_ptxas().version})")

if torch.version.cuda is None:
    raise SystemExit("CUDA is unavailable inside the bootstrapped environment because CPU-only torch is active.")

if not torch.cuda.is_available():
    raise SystemExit("CUDA runtime is present, but torch.cuda.is_available() is False inside the bootstrapped environment.")

x = torch.ones(1, device="cuda")
print(f"CUDA probe OK: {(x * 2).item():.1f}")

import vllm  # noqa: F401

spec = importlib.util.find_spec("vllm._C")
if spec is None or spec.origin is None:
    raise SystemExit("vllm._C shared library was not found after installing vLLM.")

so_path = pathlib.Path(spec.origin)
readelf_output = subprocess.check_output(["readelf", "-d", str(so_path)], text=True)
needed = re.findall(r"Shared library: \[(.*?)\]", readelf_output)
cuda_need = next((item for item in needed if item.startswith("libcudart.so.")), None)
print(f"vLLM extension path: {so_path}")
print(f"vLLM CUDA runtime dependency: {cuda_need}")

if cuda_need is not None:
    need_major = cuda_need.rsplit(".", 1)[-1]
    torch_major = str(torch.version.cuda).split(".", 1)[0]
    if need_major != torch_major:
        raise SystemExit(
            "vLLM CUDA ABI mismatch detected: "
            f"vllm._C needs {cuda_need}, but active torch provides CUDA {torch.version.cuda}. "
            "Install a vLLM build compiled for the same CUDA major as torch, or switch torch to the CUDA major vLLM expects."
        )

import vllm_omni  # noqa: F401
from vllm_omni.diffusion.attention.backends.ring.ring_globals import HAS_FA3, HAS_FLASH_ATTN

print("vLLM and vLLM-Omni import probe OK")
print(f"FlashAttention2 available: {HAS_FLASH_ATTN}")
print(f"FlashAttention3 available: {HAS_FA3}")
if not HAS_FA3:
    print("fa3-fwd is not installed; continuing with fallback attention backends.")
PY

echo "Environment bootstrap complete."
