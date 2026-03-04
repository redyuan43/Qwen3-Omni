# AI Desktop Assistant PRD

## 1. Product Overview

### 1.1 Product Name

AI Desktop Assistant

### 1.2 Product Positioning

AI Desktop Assistant is a local desktop companion built on top of Qwen3-Omni and the EMEET PIXY camera. It can see the user, hear the user, understand the desk environment, keep short-term work context, and respond with speech and camera motion.

The product is not a general chat bot. It is a work-focused desktop copilot for people who spend long hours at a desk and need lightweight hands-free assistance.

### 1.3 Target Users

- Developers
- Researchers
- Content creators
- Remote workers
- Users who frequently switch between typing, speaking, and handling physical devices on a desk

### 1.4 Core Value

- Recover work context when the user returns to the desk
- Capture spoken ideas and todos without interrupting the workflow
- Answer questions about the current desk scene using camera input
- Provide low-friction reminders without becoming noisy
- Make interaction feel physically present through camera tracking and motion feedback

## 2. Problem Statement

Users working at a desk often lose context when they step away, think aloud without recording key ideas, and need to check physical objects or devices on the desk while their software tools only understand text. Existing desktop assistants usually do not see the real workspace, cannot follow the user, and do not maintain a useful working-state model.

This product solves that by combining:

- EMEET PIXY for presence, identity, tracking, and camera motion
- Qwen3-Omni for audio, image, and short-video understanding plus speech output

## 3. Goals and Non-Goals

### 3.1 Goals

- Identify when the primary user arrives, leaves, and returns
- Keep the user framed with automatic camera tracking
- Support spoken note capture for todos, bugs, and ideas
- Support visual questions about the current desk scene
- Maintain enough short-term context to summarize what the user was doing
- Deliver concise spoken responses
- Produce an end-of-day summary

### 3.2 Non-Goals

- Full long-term memory across months of history
- Continuous full-resolution video understanding for all frames
- Multi-user collaboration in v1
- General home security monitoring
- Browser or OS automation in v1

## 4. Primary Use Scenario

The primary scenario is a solo developer working from a desk with a monitor, keyboard, notebook, cables, prototype boards, and small devices. The EMEET PIXY camera sits above the display and the Qwen3-Omni stack runs locally.

The assistant should support the full day workflow:

1. Detect the user's return to the desk and greet them with context recovery
2. Follow the user while they work or speak
3. Record spoken notes and convert them into structured entries
4. Answer questions about the visible desk environment
5. Remind the user when a useful intervention is warranted
6. Summarize the day before shutdown

## 5. User Stories

### 5.1 Presence and Context Recovery

- As a user, when I sit down at my desk, I want the system to recognize me and restore the last known work context so I can resume quickly.
- As a user, when I leave and come back, I want a short spoken recap instead of reopening multiple notes or terminals.

### 5.2 Spoken Capture

- As a user, I want to say "remember this" naturally and have the system classify it as a todo, bug, idea, or follow-up.
- As a user, I want the assistant to ask a short clarification question only when the note is too ambiguous to file correctly.

### 5.3 Visual Desk Q&A

- As a user, I want to ask questions about what is currently on my desk and get direct answers based on the live camera view.
- As a user, I want to hold up a device, cable, or note and ask the assistant to compare or describe what it sees.

### 5.4 Gentle Reminders

- As a user, I want reminders only when there is a clear reason, such as long sedentary time or an unfinished spoken note.
- As a user, I do not want frequent or random interruptions.

### 5.5 End-of-Day Summary

- As a user, I want to say "summarize today" and get a concise report of completed items, open items, and the top issues mentioned aloud during the day.

## 6. Functional Requirements

### 6.1 User Recognition and Tracking

- The system must support identifying the primary user via the EMEET face recognition pipeline.
- The system must keep the user centered when active by using the EMEET tracking pipeline.
- The system must distinguish among these states:
  - user_present
  - user_absent
  - user_returned
  - focused
  - available_for_interruption
  - speaking_note
  - interacting_with_object

### 6.2 Session Context

- The system must maintain a per-day session context.
- The session context must store:
  - last active task summary
  - captured notes
  - open todos
  - unresolved bugs/questions
  - last desk-return summary timestamp

### 6.3 Spoken Note Capture

- The system must accept spoken input from the user.
- The system must transform spoken input into structured note entries.
- The minimum note types in v1 are:
  - todo
  - idea
  - bug
  - follow_up
- The system should confirm the interpretation only when confidence is low or the entry is incomplete.

### 6.4 Desk Scene Question Answering

- The system must support live visual question answering over the current camera frame or a short captured clip.
- The user must be able to ask questions such as:
  - what is on the left side of my desk
  - which device light is on
  - are these two adapters connected correctly
  - what did I leave next to the notebook

### 6.5 Proactive Reminders

- The system must support configurable reminders based on:
  - prolonged seated duration
  - return-to-desk events
  - pending unresolved spoken notes
- The system must suppress reminders during focused or active speaking periods.

### 6.6 Spoken Responses

- The system must respond with short spoken output generated through Qwen3-Omni audio output or a local TTS fallback if needed.
- The default response style must be concise, task-oriented, and low-frequency.

### 6.7 Daily Summary

- The system must produce a summary on demand.
- The summary must include:
  - what the user completed
  - what remains open
  - key bugs/issues mentioned
  - a suggested first next action for the next session

## 7. Interaction Design Principles

- Speak only when useful
- Prefer short confirmations over long dialogue
- Preserve the user's flow state
- Use camera movement as a subtle part of interaction
- Treat the desk as part of the UI

## 8. Example End-to-End Experience

### 8.1 Morning Start

- The user sits down
- The camera recognizes the user and recenters
- The assistant says: "You were last working on the Docker network issue and the board serial debug flow."

### 8.2 Mid-Work Spoken Capture

- The user says: "Remember this, I need to test the power path on the left board after lunch."
- The assistant stores a todo and replies: "Saved as a todo for this afternoon."

### 8.3 Visual Question

- The user holds two cables in front of the desk and asks: "Do these look like the same connector?"
- The assistant analyzes the frame and answers briefly.

### 8.4 Return from Break

- The user comes back after 20 minutes
- The assistant says: "No new notes while you were away. You stopped at the serial timing check."

### 8.5 End of Day

- The user says: "Summarize today."
- The assistant provides a compact spoken and text summary.

## 9. MVP Scope

The MVP must include only these five capabilities:

1. User recognition and auto-tracking
2. Spoken capture for todos, bugs, ideas, and follow-ups
3. Live desk visual question answering
4. Leave/return context recovery
5. On-demand daily summary

## 10. Out of Scope for MVP

- Calendar integration
- Email or chat integration
- Screen capture understanding
- Autonomous task execution on the computer
- Long-term personalized memory beyond current local records

## 11. Success Metrics

### 11.1 Product Metrics

- At least 80 percent of spoken note captures require no manual correction
- At least 80 percent of desk-return summaries are judged useful by the user
- At least 70 percent of visual desk questions receive a usable answer on the first try
- Fewer than 3 unsolicited interruptions per 4-hour work block

### 11.2 System Metrics

- User recognition event should complete within 2 seconds under normal lighting
- Spoken note classification should complete within 5 seconds
- Visual question response should complete within 8 seconds for a single image capture
- Summary generation should complete within 10 seconds

## 12. Constraints

- The product runs locally on the user's machine
- Camera hardware is EMEET PIXY
- Multimodal inference is limited by Qwen3-Omni local throughput
- Continuous full-stream reasoning is too expensive and should be replaced by event-triggered capture
- Mixed text and audio output from Qwen3-Omni is not fully reliable, so response formatting must allow audio-first operation

## 13. Risks

- False reminders may cause annoyance and reduce trust
- Identity recognition may degrade in poor lighting or side angles
- Visual question quality may vary when the desk is cluttered
- Always-on sensing may create privacy concerns unless boundaries are explicit
- If the trigger policy is too aggressive, compute cost and latency will rise

## 14. Privacy and Safety Requirements

- All inference should remain local by default
- Raw media retention must be minimized
- Daily notes and summaries must be stored in local files only
- The user must be able to mute reminders and pause sensing
- The user must be able to clear the current day's local memory

## 15. Open Questions for Later Versions

- Should the product understand the computer screen in addition to the physical desk
- Should long-term memory be opt-in and searchable
- Should reminder policies adapt based on user behavior
- Should remote meeting mode be a separate product mode
