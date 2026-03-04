# AI Desktop Assistant Notes

## Current Repo Inputs

- Qwen3-Omni local wrapper already supports text, image, audio, and video input
- Qwen3-Omni local stack already supports audio output
- EMEET PIXY project already supports:
  - face tracking
  - identity recognition
  - recognize-follow
  - pose tracking
  - object tracking
  - motion/emotion presets

## Current Product Assumptions

- Single primary user in MVP
- Local-only deployment
- Event-driven multimodal inference
- Desk-focused interaction rather than room-scale monitoring

## Known Constraints

- Qwen3-Omni mixed text+audio responses are not fully reliable
- Real-time continuous multimodal reasoning is not the target path
- Recognition thresholds and reminder policy will need empirical tuning

## Next Documentation Step

Write a full technical design covering orchestrator, state machine, data model, and process topology.
