from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess
import time

from ai_desktop_assistant.config import AssistantSettings
from ai_desktop_assistant.integrations.emeet_loader import ensure_emeet_importable, load_symbol
from ai_desktop_assistant.models import PresenceSnapshot


@dataclass(frozen=True, slots=True)
class DeviceSelection:
    capture_device: str
    ptz_device: str


def discover_emeet_devices() -> DeviceSelection | None:
    try:
        result = subprocess.run(
            ["v4l2-ctl", "--list-devices"],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return None
    if result.returncode != 0:
        return None

    current_header = ""
    devices: list[str] = []
    for raw_line in result.stdout.splitlines():
        line = raw_line.rstrip()
        if not line:
            current_header = ""
            devices = []
            continue
        if not line.startswith("\t"):
            current_header = line
            devices = []
            continue
        candidate = line.strip()
        if candidate.startswith("/dev/video"):
            devices.append(candidate)
            if "EMEET PIXY" in current_header and devices:
                return DeviceSelection(capture_device=devices[0], ptz_device=devices[0])
    return None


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


class PresenceMonitor:
    def __init__(self, settings: AssistantSettings) -> None:
        ensure_emeet_importable(settings.emeet_root)
        self._settings = settings
        self._cv2 = None
        self._cap = None
        self._detector = None
        self._tracker = None

    def __enter__(self) -> "PresenceMonitor":
        import cv2

        self._cv2 = cv2
        selection = DeviceSelection(
            capture_device=self._settings.capture_device or "",
            ptz_device=self._settings.ptz_device or self._settings.capture_device or "",
        )
        if not selection.capture_device:
            discovered = discover_emeet_devices()
            if discovered is None:
                raise RuntimeError("Could not auto-discover EMEET PIXY capture device")
            selection = discovered
        self._cap = cv2.VideoCapture(selection.capture_device)
        if not self._cap.isOpened():
            raise RuntimeError(f"Cannot open capture device {selection.capture_device}")
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self._settings.capture_width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self._settings.capture_height)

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

        if self._settings.gallery_path is None or self._settings.rec_model_path is None:
            raise RuntimeError("gallery_path and rec_model_path are required for PresenceMonitor")

        gallery = load_gallery(self._settings.gallery_path)
        face_detector = face_detector_cls(face_detector_config_cls())
        face_mesh = face_mesh_cls(face_mesh_config_cls())
        embedder = embedder_cls(embedding_config_cls(model_path=str(self._settings.rec_model_path)))
        detector_config = detector_config_cls(target_label=self._settings.target_label)
        self._detector = detector_cls(face_detector, face_mesh, gallery, embedder, config=detector_config)
        ptz = ptz_cls(
            device=selection.ptz_device,
            dry_run=bool(self._settings.dry_run_ptz),
        )
        self._tracker = TrackingController(ptz)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._detector is not None:
            close = getattr(self._detector, "close", None)
            if close is not None:
                close()
        if self._cap is not None:
            self._cap.release()

    def snapshot(self) -> PresenceSnapshot:
        if self._cap is None:
            raise RuntimeError("PresenceMonitor is not open")
        ok, frame = self._cap.read()
        if not ok:
            return PresenceSnapshot(timestamp=time.time(), target_detected=False)
        observation = self._detector.detect(frame)
        self._tracker.update(observation)
        if observation is None:
            return PresenceSnapshot(timestamp=time.time(), target_detected=False)
        return PresenceSnapshot(
            timestamp=float(observation.timestamp),
            target_detected=bool(getattr(observation, "is_target", True)),
            target_label=getattr(observation, "label", self._settings.target_label),
            confidence=float(getattr(observation, "score", 0.0)),
            ratio=float(getattr(observation, "ratio", 0.0)),
        )
