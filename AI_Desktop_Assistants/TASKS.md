# AI Desktop Assistant Tasks

## Phase 1

- Define technical architecture and state machine
- Choose runtime entrypoint and service layout
- Define local storage paths and schema
- Define trigger rules for note capture, return detection, and reminders

## Phase 2

- Implement EMEET bridge process for presence, frame capture, and PTZ control
- Implement bridge client ingestion from EMEET into Omni orchestrator
- Implement Qwen3-Omni request wrapper for desk Q&A and summaries
- Implement spoken note capture pipeline
- Implement session context persistence

## Phase 3

- Implement reminder policy engine
- Implement daily summary generation
- Add CLI or local control interface
- Add logging and diagnostics

## Phase 4

- Add tests
- Run Qwen-only, EMEET-only, and bridge-integrated validation on local hardware
- Tune thresholds for false positives and reminder frequency
