# AI Desktop Assistant Technical Spec

## 1. Scope

This document defines the MVP technical architecture for `AI Desktop Assistant`, a local desk companion built on top of:

- the existing `qwen-omni-stack` wrapper service in this repository
- the sibling `../emeet-pixy-face-tracker` repository for camera, identity, and PTZ support

Current implementation note:

- the assistant now runs in split environments
- `Omni .venv` owns orchestration, storage, and Qwen calls
- `EMEET .venv` owns camera, identity, and PTZ through a local bridge service

The purpose of this spec is to be implementation-complete for:

- a complete technical design
- a first runnable code skeleton
- a testable local workflow

## 2. MVP Boundaries

### 2.1 Included

- user identity recognition
- passive presence tracking
- PTZ framing of the target user
- push-to-talk note capture
- desk visual question answering using a captured frame
- leave/return context recovery
- on-demand daily summary
- concise spoken output

### 2.2 Excluded

- always-on microphone / VAD / wake-word
- screen understanding
- long-term cross-day memory
- browser or OS automation
- remote multi-user support
- continuous video reasoning over the full stream

## 3. Runtime Shape

The MVP runtime is fixed to `Daemon + CLI`, with a local `EMEET bridge` process between the two Python environments.

### 3.1 Daemon

Command:

```bash
ai-desktop-assistant run
```

Responsibilities:

- monitor target presence
- keep PTZ framing active
- detect leave/return transitions
- emit return summaries
- emit low-frequency sedentary reminders
- write runtime status and session changes to local storage

The daemon reads presence and captured frames from the local EMEET bridge, not from direct camera access.

The daemon runs in the foreground in v1. No systemd or supervisor integration is part of MVP.

### 3.2 CLI

Commands:

- `ai-desktop-assistant status`
- `ai-desktop-assistant note`
- `ai-desktop-assistant ask-desk`
- `ai-desktop-assistant summarize`

Responsibilities:

- direct user-triggered note capture
- direct user-triggered desk Q&A
- direct user-triggered daily summary
- runtime inspection

### 3.3 Coordination Model

The daemon and CLI do not communicate over sockets, HTTP, or a message bus in v1.

They coordinate through shared local state:

- `var/desktop_assistant/runtime.json`
- `var/desktop_assistant/sessions/YYYY-MM-DD/session.json`
- `var/desktop_assistant/sessions/YYYY-MM-DD/events.ndjson`

This is intentional for the MVP because it reduces implementation complexity and keeps debugging local and transparent.

## 4. External Dependencies and Integration Strategy

### 4.1 Qwen3-Omni Integration

The assistant reuses the existing wrapper service in this repo.

Base contract:

- `GET /readyz`
- `POST /api/v1/infer`

No new endpoints are added to the wrapper service for MVP.

### 4.2 EMEET Integration

The assistant does not directly import EMEET camera/vision modules from the `Omni .venv` at runtime.

Instead:

- the sibling repo is used by a local bridge process running under `../emeet-pixy-face-tracker/.venv`
- the assistant talks to that bridge over local HTTP

The bridge imports from the sibling repo:

- default root: `../emeet-pixy-face-tracker`
- override: `AI_DESKTOP_ASSISTANT_EMEET_ROOT`

The assistant itself does not invoke sibling CLI entrypoints as the primary integration path and does not require `mediapipe` or `onnxruntime` in the `Omni .venv`.

### 4.3 Minimal Required EMEET Modules

The assistant only depends on these library-level capabilities:

- `emeet_pixy.vision.face_detection.MediaPipeFaceDetector`
- `emeet_pixy.vision.face_mesh.MediaPipeFaceMeshDetector`
- `emeet_pixy.vision.face_gallery.load_gallery`
- `emeet_pixy.vision.face_identity.ArcFaceEmbedder`
- `emeet_pixy.vision.recognize_follow_detector.RecognizeFollowDetector`
- `emeet_pixy.ptz.PTZController`

The assistant does not reuse the blocking UI loop from `TargetFollower.run()`.

## 5. Dependency Policy

The current repository keeps the desktop assistant dependencies behind an optional extra:

- `desktop_assistant`

Required packages for the `Omni` environment MVP:

- `sounddevice`

Required packages for the `EMEET` environment MVP:

- `opencv-contrib-python`
- `mediapipe`
- `onnxruntime`

Not part of the desktop assistant MVP dependency set:

- `scipy`
- `matplotlib`
- `PyYAML`

## 6. Device Discovery

### 6.1 Camera and PTZ Defaults

The assistant daemon does not perform direct device discovery in the `Omni` environment.

Device selection is owned by the `EMEET bridge`, which defaults to:

- camera source `0`
- PTZ device `/dev/video0`

### 6.2 Override Rules

The following config inputs override discovery:

- `AI_DESKTOP_ASSISTANT_CAPTURE_DEVICE`
- `AI_DESKTOP_ASSISTANT_PTZ_DEVICE`
- CLI `--capture-device`
- CLI `--ptz-device`

If discovery fails and no explicit device is provided, startup must fail with a clear error.

### 6.3 Capture Strategy

The assistant uses OpenCV with explicit device paths where possible:

- `cv2.VideoCapture("/dev/video0")`

This avoids relying on unstable integer camera indexes.

## 7. Qwen Request Strategy

### 7.1 General Rule

All assistant requests use the existing wrapper API and the existing media validation rules from this repository.

### 7.2 Audio Response Strategy

The assistant must not rely on `text,audio` mixed responses because the existing repo documents that mixed output is not fully reliable.

Instead, any response that needs speech uses a two-step flow:

1. request text from Qwen
2. request audio using the produced text as a new input

This applies to:

- return summaries
- note confirmations
- desk Q&A when `--speak` is enabled
- daily summaries when `--speak` is enabled
- sedentary reminders

### 7.3 Structured Output Strategy

For note capture and daily summary, Qwen is instructed to return strict JSON in text mode.

The client validates JSON after receipt and raises explicit parsing errors when the response is invalid.

## 8. Prompt Contracts

### 8.1 Note Capture Prompt

The assistant converts input speech or text into:

```json
{
  "raw_text": "string",
  "kind": "todo|idea|bug|follow_up",
  "title": "string",
  "body": "string",
  "confidence": 0.0,
  "needs_confirmation": false
}
```

Rules:

- `title` is required and concise
- `body` may be empty but should contain detail if available
- `confidence` is a float in `[0, 1]`
- if confidence is low or the title/body are ambiguous, `needs_confirmation=true`

### 8.2 Desk Q&A Prompt

Input:

- `prompt`
- a captured image

Output:

- short plain text
- at most 4 sentences
- may explicitly say uncertainty when visual evidence is weak

### 8.3 Return Summary Prompt

Input:

- most recent focus context
- recent notes
- unresolved items

Output:

- short plain text
- at most 2 sentences
- optimized for context recovery, not full summarization

### 8.4 Daily Summary Prompt

Output contract:

```json
{
  "summary_text": "string",
  "completed": ["string"],
  "open_items": ["string"],
  "top_issues": ["string"],
  "next_action": "string"
}
```

## 9. State Model

### 9.1 Presence State

Presence state is one of:

- `absent`
- `present`
- `returned`

Rules:

- transition to `present` after at least 3 consecutive successful target detections
- transition to `absent` after the target is missing for `absence_grace_seconds`
- when state changes `absent -> present`, emit the transient event `returned`

### 9.2 Interaction State

Interaction state is one of:

- `idle`
- `tracking`
- `summarizing_return`
- `recording_note`
- `answering_visual_question`
- `summarizing_day`
- `muted`

Rules:

- daemon starts in `idle`
- successful presence detection moves the daemon into `tracking`
- a return event moves the daemon into `summarizing_return`
- `note` command moves the action scope into `recording_note`
- `ask-desk` moves the action scope into `answering_visual_question`
- `summarize` moves the action scope into `summarizing_day`

### 9.3 Reminder Policy

MVP reminder rules are intentionally minimal:

- trigger one sedentary reminder when the user has been continuously present for 90 minutes
- do not trigger again until 30 minutes have passed

Suppress reminders when:

- muted
- recording a note
- answering a desk question
- speaking a return summary

## 10. Storage Design

The assistant stores data under:

```text
var/desktop_assistant/
├── runtime.json
├── sessions/
│   └── YYYY-MM-DD/
│       ├── session.json
│       ├── events.ndjson
│       └── artifacts/
│           ├── audio/
│           └── images/
```

### 10.1 runtime.json

Fields:

- `status`
- `capture_device`
- `ptz_device`
- `target_label`
- `presence_state`
- `last_seen_at`
- `last_error`
- `updated_at`

### 10.2 session.json

Fields:

- `date`
- `last_focus_summary`
- `last_presence_state`
- `seated_since`
- `last_return_summary_at`
- `last_reminder_at`
- `notes`
- `interactions`
- `daily_summary`

### 10.3 NoteEntry

Fields:

- `note_id`
- `kind`
- `title`
- `body`
- `raw_text`
- `confidence`
- `needs_confirmation`
- `source`
- `artifact_path`
- `created_at`

### 10.4 InteractionRecord

Fields:

- `interaction_id`
- `kind`
- `prompt`
- `response_text`
- `response_audio_path`
- `artifact_path`
- `created_at`

### 10.5 Write Semantics

- `session.json` uses atomic replace
- `events.ndjson` appends one JSON record per line
- artifact files are stored under the same day folder and referenced from the session record

## 11. Module Layout

The implementation package is:

```text
src/ai_desktop_assistant/
├── __init__.py
├── cli.py
├── config.py
├── models.py
├── session_store.py
├── orchestrator.py
├── policies.py
├── prompts.py
├── audio_io.py
├── capture.py
├── runtime_state.py
└── integrations/
    ├── __init__.py
    ├── emeet_loader.py
    ├── emeet_runtime.py
    └── qwen_client.py
```

### 11.1 cli.py

Typer-based CLI entrypoint for:

- `run`
- `status`
- `note`
- `ask-desk`
- `summarize`

### 11.2 config.py

Defines `AssistantSettings` and resolves:

- repo root
- wrapper base URL
- sibling repo root
- capture device
- PTZ device
- identity model paths
- runtime thresholds

### 11.3 models.py

Contains persisted and runtime-facing data models:

- `NoteKind`
- `InteractionKind`
- `NoteEntry`
- `InteractionRecord`
- `DailySummary`
- `SessionState`
- `RuntimeState`
- `PresenceSnapshot`

### 11.4 session_store.py

Encapsulates:

- loading today’s session
- atomic saving
- event append logging
- note persistence
- interaction persistence
- summary persistence
- artifact directory allocation

### 11.5 prompts.py

Owns all prompt text and JSON format instructions.

### 11.6 integrations/qwen_client.py

Owns:

- wrapper readiness checks
- request building
- structured output parsing
- two-step text-to-audio flow

### 11.7 integrations/emeet_loader.py

Resolves sibling repo imports and injects the path into `sys.path`.

### 11.8 emeet_bridge.py

Runs under the `EMEET .venv` and owns:

- device access
- frame capture loop
- target recognition snapshots
- PTZ tracking helper logic
- local HTTP endpoints

### 11.9 integrations/emeet_bridge_client.py

Runs under the `Omni .venv` and owns:

- bridge health checks
- presence polling
- remote frame capture

### 11.9 capture.py

Captures a single still frame and stores it under the session artifact directory.

### 11.10 audio_io.py

Implements:

- recording WAV audio with `sounddevice`
- playback of generated WAV audio

All imports are lazy so tests can run without audio hardware.

### 11.11 policies.py

Pure decision logic for:

- return summary emission
- reminder emission
- reminder suppression

### 11.12 orchestrator.py

The top-level workflow coordinator.

Responsibilities:

- process presence updates
- handle return events
- trigger reminders
- capture notes
- answer desk questions
- generate daily summaries
- update runtime state

## 12. Error Handling

Startup must fail clearly when:

- EMEET bridge cannot be reached
- required gallery/model files are missing
- no capture device can be discovered
- Qwen wrapper is not ready

Runtime must degrade gracefully when:

- Qwen requests fail
- playback fails
- capture of an optional frame fails for a user-triggered action

Expected runtime behavior:

- preserve daemon loop when possible
- update `runtime.json.last_error`
- append a diagnostic event
- avoid corrupting session data

## 13. Testing Strategy

### 13.1 Unit Tests

Required coverage:

- settings resolution
- sibling repo loading
- session storage round-trip
- runtime file read/write
- Qwen structured parsing
- policy decisions
- orchestrator event handling
- CLI parameter handling

### 13.2 Mocked Integration Tests

- fake Qwen client for note capture
- fake Qwen client for desk Q&A
- fake presence snapshots for return transitions
- shared session store use across daemon and CLI code paths

### 13.3 Manual Hardware Validation

Required manual checks:

1. EMEET bridge starts under `../emeet-pixy-face-tracker/.venv`
2. daemon starts after the bridge is healthy
3. target presence moves runtime to `present`
4. leave and return emits exactly one summary
5. note capture writes a structured note
6. desk Q&A captures a frame through the bridge and stores an interaction
7. daily summary writes JSON summary and optional audio
8. wrapper or bridge failure is reported cleanly

## 14. Acceptance Criteria

The MVP is accepted when:

- `TECH_SPEC.md` fully matches the implemented skeleton
- the new CLI script is importable and testable
- mocked tests pass locally
- no existing `qwen_omni_stack` tests regress
- the assistant package can run without modifying the existing wrapper API
