from __future__ import annotations

import argparse
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import os
import shutil
import subprocess
import threading
import time

from ai_desktop_assistant.integrations.emeet_loader import ensure_emeet_importable, load_symbol


def _resolve_path(value: str | Path, *, root: Path) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = (root / path).resolve()
    return path


def parse_camera_source(value: str) -> int | str:
    stripped = str(value).strip()
    if stripped.isdigit():
        return int(stripped)
    return stripped


@dataclass(frozen=True, slots=True)
class BridgeSettings:
    root_dir: Path
    emeet_root: Path
    host: str
    port: int
    camera_source: str
    capture_device: str
    ptz_device: str
    capture_width: int
    capture_height: int
    target_label: str
    gallery_path: Path
    rec_model_path: Path
    dry_run_ptz: bool
    poll_interval_seconds: float
    ffmpeg_input_format: str = "yuyv422"
    ffmpeg_video_size: str = "640x480"

    @classmethod
    def from_env(
        cls,
        *,
        host: str | None = None,
        port: int | None = None,
    ) -> "BridgeSettings":
        root_dir = Path(os.getenv("QWEN_OMNI_ROOT_DIR") or Path(__file__).resolve().parents[2]).resolve()
        emeet_root = Path(
            os.getenv("AI_DESKTOP_ASSISTANT_EMEET_ROOT") or (root_dir.parent / "emeet-pixy-face-tracker")
        ).expanduser().resolve()
        capture_device = os.getenv("AI_DESKTOP_ASSISTANT_CAPTURE_DEVICE", "/dev/video0")
        return cls(
            root_dir=root_dir,
            emeet_root=emeet_root,
            host=host or os.getenv("AI_DESKTOP_ASSISTANT_EMEET_BRIDGE_HOST", "127.0.0.1"),
            port=port or int(os.getenv("AI_DESKTOP_ASSISTANT_EMEET_BRIDGE_PORT", "8010")),
            camera_source=os.getenv("AI_DESKTOP_ASSISTANT_EMEET_CAMERA", "0"),
            capture_device=capture_device,
            ptz_device=os.getenv("AI_DESKTOP_ASSISTANT_PTZ_DEVICE", capture_device),
            capture_width=int(os.getenv("AI_DESKTOP_ASSISTANT_CAPTURE_WIDTH", "1280")),
            capture_height=int(os.getenv("AI_DESKTOP_ASSISTANT_CAPTURE_HEIGHT", "720")),
            target_label=os.getenv("AI_DESKTOP_ASSISTANT_TARGET_LABEL", "dgx"),
            gallery_path=_resolve_path(
                os.getenv("AI_DESKTOP_ASSISTANT_GALLERY_PATH", str(emeet_root / "var" / "face_gallery.json")),
                root=root_dir,
            ),
            rec_model_path=_resolve_path(
                os.getenv("AI_DESKTOP_ASSISTANT_REC_MODEL_PATH", str(emeet_root / "models" / "arcfaceresnet100-8.onnx")),
                root=root_dir,
            ),
            dry_run_ptz=os.getenv("AI_DESKTOP_ASSISTANT_DRY_RUN_PTZ", "").lower() in {"1", "true", "yes"},
            poll_interval_seconds=float(os.getenv("AI_DESKTOP_ASSISTANT_EMEET_POLL_INTERVAL_SECONDS", "0.1")),
            ffmpeg_input_format=os.getenv("AI_DESKTOP_ASSISTANT_FFMPEG_INPUT_FORMAT", "yuyv422"),
            ffmpeg_video_size=os.getenv("AI_DESKTOP_ASSISTANT_FFMPEG_VIDEO_SIZE", "640x480"),
        )


class TrackingController:
    def __init__(self, ptz_controller, *, adjust_gain: float = 0.2) -> None:
        self._ptz = ptz_controller
        self._adjust_gain = adjust_gain
        self._last_apply_at = 0.0

    def update(self, observation) -> None:
        if observation is None:
            return
        now = time.time()
        if now - self._last_apply_at < 0.2:
            return
        frame_w, frame_h = observation.frame_size
        center_x, center_y = observation.center
        off_x = (center_x - (frame_w / 2.0)) / frame_w
        off_y = (center_y - (frame_h / 2.0)) / frame_h
        pan_step = int(-off_x * self._ptz.limits.pan_max * self._adjust_gain)
        tilt_step = int(-off_y * self._ptz.limits.tilt_max * self._adjust_gain)
        zoom_step = 0
        ratio = float(getattr(observation, "ratio", 0.12))
        if ratio < 0.08:
            zoom_step = 1
        elif ratio > 0.16:
            zoom_step = -1
        self._ptz.set(
            pan=self._ptz.state.pan + pan_step,
            tilt=self._ptz.state.tilt + tilt_step,
            zoom=self._ptz.state.zoom + zoom_step,
        )
        self._last_apply_at = now


class FrameSource:
    def read(self) -> tuple[bool, object, bytes | None]:
        raise NotImplementedError

    def close(self) -> None:
        return None


class OpenCVFrameSource(FrameSource):
    def __init__(self, cv2_module, camera_source: int | str, *, width: int, height: int) -> None:
        self._cv2 = cv2_module
        self._cap = cv2_module.VideoCapture(camera_source)
        if not self._cap.isOpened():
            raise RuntimeError(f"Cannot open camera source {camera_source} with OpenCV")
        self._cap.set(cv2_module.CAP_PROP_FRAME_WIDTH, width)
        self._cap.set(cv2_module.CAP_PROP_FRAME_HEIGHT, height)

    def read(self) -> tuple[bool, object, bytes | None]:
        ok, frame = self._cap.read()
        if not ok:
            return False, None, None
        success, encoded = self._cv2.imencode(".jpg", frame)
        return ok, frame, (encoded.tobytes() if success else None)

    def close(self) -> None:
        self._cap.release()


class FfmpegFrameSource(FrameSource):
    def __init__(self, cv2_module, capture_device: str, *, input_format: str, video_size: str) -> None:
        self._cv2 = cv2_module
        self._capture_device = capture_device
        self._input_format = input_format
        self._video_size = video_size
        self._ffmpeg = shutil.which("ffmpeg")
        if self._ffmpeg is None:
            raise RuntimeError("ffmpeg is required for fallback frame capture but was not found in PATH")

    def read(self) -> tuple[bool, object, bytes | None]:
        import numpy as np

        cmd = [
            self._ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "video4linux2",
            "-input_format",
            self._input_format,
            "-video_size",
            self._video_size,
            "-i",
            self._capture_device,
            "-frames:v",
            "1",
            "-f",
            "image2pipe",
            "-vcodec",
            "mjpeg",
            "-",
        ]
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
            timeout=5,
        )
        if proc.returncode != 0 or not proc.stdout:
            detail = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"ffmpeg frame capture failed: {detail or proc.returncode}")
        frame_bytes = proc.stdout
        buffer = np.frombuffer(frame_bytes, dtype=np.uint8)
        decoded = self._cv2.imdecode(buffer, self._cv2.IMREAD_COLOR)
        if decoded is None:
            raise RuntimeError("ffmpeg frame capture returned bytes but OpenCV could not decode the JPEG")
        return True, decoded, frame_bytes

    def close(self) -> None:
        return None


class EmeetBridgeRuntime:
    def __init__(self, settings: BridgeSettings) -> None:
        self._settings = settings
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._cv2 = None
        self._frame_source: FrameSource | None = None
        self._frame_source_name = "uninitialized"
        self._detector = None
        self._ptz = None
        self._tracker = None
        self._last_presence: dict[str, object] = {
            "timestamp": 0.0,
            "target_detected": False,
            "target_label": None,
            "confidence": None,
            "ratio": None,
            "tracking_state": "starting",
            "last_error": None,
        }
        self._last_frame: bytes | None = None
        self._last_frame_timestamp: float | None = None
        self._last_error: str | None = None

    def start(self) -> None:
        ensure_emeet_importable(self._settings.emeet_root)
        if not self._settings.gallery_path.is_file():
            raise RuntimeError(f"Gallery file not found: {self._settings.gallery_path}")
        if not self._settings.rec_model_path.is_file():
            raise RuntimeError(f"Recognition model not found: {self._settings.rec_model_path}")

        import cv2

        self._cv2 = cv2
        try:
            self._frame_source = OpenCVFrameSource(
                cv2,
                parse_camera_source(self._settings.camera_source),
                width=self._settings.capture_width,
                height=self._settings.capture_height,
            )
            self._frame_source_name = "opencv"
        except RuntimeError:
            self._frame_source = FfmpegFrameSource(
                cv2,
                self._settings.capture_device,
                input_format=self._settings.ffmpeg_input_format,
                video_size=self._settings.ffmpeg_video_size,
            )
            self._frame_source_name = "ffmpeg"

        face_detector_cls = load_symbol(
            "emeet_pixy.vision.face_detection",
            "MediaPipeFaceDetector",
            emeet_root=self._settings.emeet_root,
        )
        face_detector_config_cls = load_symbol(
            "emeet_pixy.vision.face_detection",
            "FaceDetectorConfig",
            emeet_root=self._settings.emeet_root,
        )
        face_mesh_cls = load_symbol(
            "emeet_pixy.vision.face_mesh",
            "MediaPipeFaceMeshDetector",
            emeet_root=self._settings.emeet_root,
        )
        face_mesh_config_cls = load_symbol(
            "emeet_pixy.vision.face_mesh",
            "FaceMeshConfig",
            emeet_root=self._settings.emeet_root,
        )
        load_gallery = load_symbol(
            "emeet_pixy.vision.face_gallery",
            "load_gallery",
            emeet_root=self._settings.emeet_root,
        )
        embedder_cls = load_symbol(
            "emeet_pixy.vision.face_identity",
            "ArcFaceEmbedder",
            emeet_root=self._settings.emeet_root,
        )
        embedding_config_cls = load_symbol(
            "emeet_pixy.vision.face_identity",
            "FaceEmbeddingConfig",
            emeet_root=self._settings.emeet_root,
        )
        detector_cls = load_symbol(
            "emeet_pixy.vision.recognize_follow_detector",
            "RecognizeFollowDetector",
            emeet_root=self._settings.emeet_root,
        )
        detector_config_cls = load_symbol(
            "emeet_pixy.vision.recognize_follow_detector",
            "RecognizeFollowConfig",
            emeet_root=self._settings.emeet_root,
        )
        ptz_cls = load_symbol("emeet_pixy.ptz", "PTZController", emeet_root=self._settings.emeet_root)

        gallery = load_gallery(self._settings.gallery_path)
        if gallery.get(self._settings.target_label) is None:
            raise RuntimeError(f"Target label {self._settings.target_label!r} not found in {self._settings.gallery_path}")

        face_detector = face_detector_cls(face_detector_config_cls())
        face_mesh = face_mesh_cls(face_mesh_config_cls())
        embedder = embedder_cls(embedding_config_cls(model_path=str(self._settings.rec_model_path)))
        detector_config = detector_config_cls(target_label=self._settings.target_label)
        self._detector = detector_cls(face_detector, face_mesh, gallery, embedder, config=detector_config)
        self._ptz = ptz_cls(device=self._settings.ptz_device, dry_run=bool(self._settings.dry_run_ptz))
        self._tracker = TrackingController(self._ptz)

        self._thread = threading.Thread(target=self._run_loop, name="emeet-bridge-loop", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        if self._detector is not None:
            close = getattr(self._detector, "close", None)
            if close is not None:
                close()
        if self._frame_source is not None:
            self._frame_source.close()

    def _run_loop(self) -> None:
        assert self._frame_source is not None
        assert self._detector is not None
        assert self._tracker is not None
        while not self._stop_event.is_set():
            try:
                ok, frame, frame_bytes = self._frame_source.read()
                now = time.time()
                if not ok:
                    self._set_error(
                        f"Failed to read frame from camera source {self._settings.camera_source}",
                        timestamp=now,
                    )
                    time.sleep(self._settings.poll_interval_seconds)
                    continue
                observation = self._detector.detect(frame)
                self._tracker.update(observation)
                tracking_state = str(getattr(self._detector, "status_text", "tracking" if observation is not None else "no_face"))
                with self._lock:
                    self._last_presence = {
                        "timestamp": float(getattr(observation, "timestamp", now)),
                        "target_detected": observation is not None and bool(getattr(observation, "is_target", True)),
                        "target_label": getattr(observation, "label", self._settings.target_label) if observation is not None else None,
                        "confidence": float(getattr(observation, "score", 0.0)) if observation is not None else None,
                        "ratio": float(getattr(observation, "ratio", 0.0)) if observation is not None else None,
                        "tracking_state": tracking_state,
                        "last_error": None,
                    }
                    if frame_bytes is not None:
                        self._last_frame = frame_bytes
                        self._last_frame_timestamp = now
                    self._last_error = None
            except Exception as exc:  # pragma: no cover - hardware/runtime dependent
                self._set_error(str(exc), timestamp=time.time())
                time.sleep(self._settings.poll_interval_seconds)

    def _set_error(self, message: str, *, timestamp: float) -> None:
        with self._lock:
            self._last_error = message
            self._last_presence = {
                "timestamp": timestamp,
                "target_detected": False,
                "target_label": None,
                "confidence": None,
                "ratio": None,
                "tracking_state": "error",
                "last_error": message,
            }

    def health_payload(self) -> dict[str, object]:
        with self._lock:
            return {
                "status": "ok" if self._thread is not None and self._thread.is_alive() else "not_ready",
                "camera_source": self._settings.camera_source,
                "capture_device": self._settings.capture_device,
                "ptz_device": self._settings.ptz_device,
                "target_label": self._settings.target_label,
                "dry_run_ptz": self._settings.dry_run_ptz,
                "tracking_active": self._thread is not None and self._thread.is_alive(),
                "frame_source": self._frame_source_name,
                "last_error": self._last_error,
            }

    def presence_payload(self) -> dict[str, object]:
        with self._lock:
            return dict(self._last_presence)

    def capture_frame(self) -> tuple[bytes, dict[str, str]]:
        with self._lock:
            if self._last_frame is None:
                raise RuntimeError("No captured frame is available yet")
            headers = {
                "X-Capture-Timestamp": str(self._last_frame_timestamp or time.time()),
                "X-Device": self._settings.capture_device,
            }
            return self._last_frame, headers

    def reset_ptz(self) -> bool:
        if self._ptz is None:
            return False
        return bool(self._ptz.reset())


def _build_handler(runtime: EmeetBridgeRuntime):
    class BridgeHandler(BaseHTTPRequestHandler):
        def _write_json(self, payload: dict[str, object], *, status: HTTPStatus = HTTPStatus.OK) -> None:
            encoded = (json.dumps(payload, ensure_ascii=True) + "\n").encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/healthz":
                self._write_json(runtime.health_payload())
                return
            if self.path == "/presence":
                self._write_json(runtime.presence_payload())
                return
            self._write_json({"error": f"unknown path {self.path}"}, status=HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:  # noqa: N802
            if self.path == "/capture/frame":
                try:
                    image_bytes, headers = runtime.capture_frame()
                except RuntimeError as exc:
                    self._write_json({"error": str(exc)}, status=HTTPStatus.SERVICE_UNAVAILABLE)
                    return
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(image_bytes)))
                for key, value in headers.items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(image_bytes)
                return
            if self.path == "/ptz/reset":
                ok = runtime.reset_ptz()
                self._write_json({"status": "ok" if ok else "failed"})
                return
            self._write_json({"error": f"unknown path {self.path}"}, status=HTTPStatus.NOT_FOUND)

        def log_message(self, format: str, *args) -> None:  # noqa: A003
            return None

    return BridgeHandler


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Local EMEET bridge for AI Desktop Assistant")
    parser.add_argument("--host", default=None, help="Bridge listen host")
    parser.add_argument("--port", default=None, type=int, help="Bridge listen port")
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_arg_parser().parse_args(argv)
    settings = BridgeSettings.from_env(host=args.host, port=args.port)
    runtime = EmeetBridgeRuntime(settings)
    runtime.start()
    server = ThreadingHTTPServer((settings.host, settings.port), _build_handler(runtime))
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        runtime.close()


if __name__ == "__main__":
    main()
