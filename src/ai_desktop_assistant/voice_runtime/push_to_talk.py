from __future__ import annotations

from collections.abc import Callable
import importlib.util
import os
import shutil
import time
from subprocess import DEVNULL, CalledProcessError, check_output, run


def _module_available(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def detect_available_backends() -> dict[str, bool]:
    return {
        "keyboard": _module_available("keyboard"),
        "pynput": _module_available("pynput"),
        "xdotool": shutil.which("xdotool") is not None,
        "xset": shutil.which("xset") is not None,
        "can_use_keyboard": _module_available("keyboard") and os.geteuid() == 0,
    }


def resolve_backend(preferred: str) -> str:
    backends = detect_available_backends()
    preferred = preferred.lower()
    if preferred == "auto":
        if backends["can_use_keyboard"]:
            return "keyboard"
        if backends["pynput"]:
            return "pynput"
        if backends["keyboard"]:
            return "keyboard"
    elif preferred in {"keyboard", "pynput"}:
        if backends.get(preferred):
            return preferred
    raise RuntimeError(
        "No supported push-to-talk backend is available. Install `pynput` or `keyboard`, "
        "or switch back to `AI_DESKTOP_ASSISTANT_VOICE_INPUT_MODE=vad`."
    )


def read_caps_lock_state() -> bool | None:
    try:
        output = check_output(["xset", "q"], text=True, stderr=DEVNULL)
    except (FileNotFoundError, CalledProcessError):
        return None
    for line in output.splitlines():
        if "Caps Lock:" not in line:
            continue
        return "on" in line.split("Caps Lock:", 1)[1].split()
    return None


def restore_caps_lock_state(initial_state: bool | None) -> None:
    if initial_state is None:
        return
    current_state = read_caps_lock_state()
    if current_state is None or current_state == initial_state:
        return
    run(["xdotool", "key", "Caps_Lock"], check=False, stdout=DEVNULL, stderr=DEVNULL)


class PushToTalkKeyListener:
    def __init__(
        self,
        *,
        key: str,
        backend: str,
        restore_key: bool,
        on_press: Callable[[float, bool | None], None],
        on_release: Callable[[float], None],
    ) -> None:
        if key != "caps_lock":
            raise RuntimeError(f"Unsupported push-to-talk key: {key}")
        self.key = key
        self.backend = resolve_backend(backend)
        self.restore_key = restore_key
        self.on_press = on_press
        self.on_release = on_release
        self._listener = None

    def start(self) -> None:
        if self.backend == "keyboard":
            self._start_keyboard_listener()
            return
        self._start_pynput_listener()

    def stop(self) -> None:
        listener = self._listener
        self._listener = None
        if listener is None:
            return
        stop = getattr(listener, "stop", None)
        if callable(stop):
            stop()
        if self.backend == "keyboard":
            import keyboard

            keyboard.unhook(listener)

    def _start_keyboard_listener(self) -> None:
        import keyboard

        def handle(event) -> None:
            now = event.time if getattr(event, "time", None) is not None else time.time()
            if event.event_type == "down":
                caps_state = None if not self.restore_key else read_caps_lock_state()
                self.on_press(now, caps_state)
                return
            if event.event_type == "up":
                self.on_release(now)

        self._listener = keyboard.hook_key("caps lock", handle, suppress=True)

    def _start_pynput_listener(self) -> None:
        from pynput import keyboard

        def handle_press(key) -> None:
            if key != keyboard.Key.caps_lock:
                return
            if not self.restore_key:
                self.on_press(time.time(), None)
                return
            current_state = read_caps_lock_state()
            inferred_initial_state = None if current_state is None else (not current_state)
            self.on_press(time.time(), inferred_initial_state)

        def handle_release(key) -> None:
            if key != keyboard.Key.caps_lock:
                return
            self.on_release(time.time())

        self._listener = keyboard.Listener(on_press=handle_press, on_release=handle_release)
        self._listener.start()
