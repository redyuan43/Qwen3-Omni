from __future__ import annotations

from dataclasses import dataclass

from ai_desktop_assistant.models import IntentKind


@dataclass(slots=True)
class IntentDecision:
    intent: IntentKind
    confidence: float
    reply_mode: str
    normalized_text: str
    reason: str


class IntentRouter:
    def __init__(self, *, qwen_client) -> None:
        self._qwen_client = qwen_client

    def classify(self, transcript: str, *, conversation_active: bool) -> IntentDecision:
        payload = self._qwen_client.classify_intent(transcript, conversation_active=conversation_active)
        return IntentDecision(
            intent=IntentKind(payload.get("intent", IntentKind.UNKNOWN.value)),
            confidence=float(payload.get("confidence", 0.0)),
            reply_mode=str(payload.get("reply_mode", "direct")),
            normalized_text=str(payload.get("normalized_text", transcript)).strip() or transcript.strip(),
            reason=str(payload.get("reason", "")),
        )
