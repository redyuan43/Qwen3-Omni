from ai_desktop_assistant.models import IntentKind
from ai_desktop_assistant.voice_runtime.intent_router import IntentRouter


class FakeQwenClient:
    def classify_intent(self, transcript: str, *, conversation_active: bool) -> dict:
        assert transcript == "帮我记一下下午测板子"
        assert conversation_active is False
        return {
            "intent": "note_capture",
            "confidence": 0.93,
            "reply_mode": "direct",
            "normalized_text": transcript,
            "reason": "explicit remember intent",
        }


def test_intent_router_maps_payload() -> None:
    router = IntentRouter(qwen_client=FakeQwenClient())
    decision = router.classify("帮我记一下下午测板子", conversation_active=False)
    assert decision.intent == IntentKind.NOTE_CAPTURE
    assert decision.confidence == 0.93
    assert decision.normalized_text == "帮我记一下下午测板子"
