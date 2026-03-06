from __future__ import annotations


def build_note_prompt(raw_text: str) -> str:
    return (
        "You are a desk assistant that extracts structured work notes.\n"
        "Return strict JSON only with keys: raw_text, kind, title, body, confidence, needs_confirmation.\n"
        "kind must be one of: todo, idea, bug, follow_up.\n"
        "confidence must be a float between 0 and 1.\n"
        f"User note:\n{raw_text.strip()}"
    )


def build_return_summary_prompt(context_text: str) -> str:
    return (
        "You are a desktop assistant restoring work context.\n"
        "Write at most 2 concise sentences. Focus on what the user was doing and the next useful thing to resume.\n"
        f"Context:\n{context_text.strip()}"
    )


def build_desk_qa_prompt(question: str) -> str:
    return (
        "You are answering a question about the current desktop scene.\n"
        "Answer in at most 4 concise sentences. If uncertain, say so explicitly.\n"
        f"Question: {question.strip()}"
    )


def build_daily_summary_prompt(context_text: str) -> str:
    return (
        "You summarize a local work session.\n"
        "Return strict JSON only with keys: summary_text, completed, open_items, top_issues, next_action.\n"
        "completed, open_items, top_issues must be arrays of strings.\n"
        "Do not wrap the JSON in markdown fences.\n"
        "Keep completed, open_items, and top_issues concise with at most 3 items each.\n"
        f"Session context:\n{context_text.strip()}"
    )


def build_speak_text_prompt(text: str) -> str:
    cleaned = " ".join(text.strip().split())
    return (
        "请直接朗读下面这段文字，不要添加、不要解释、不要改写，也不要补充任何额外内容。"
        "只输出对应语音。\n"
        f"朗读文本：{cleaned}"
    )


def build_transcribe_prompt() -> str:
    return (
        "Transcribe the attached audio into plain text.\n"
        "Return only the transcript text. Do not add commentary."
    )


def build_intent_router_prompt(transcript: str, *, conversation_active: bool) -> str:
    return (
        "You are a local desktop voice router.\n"
        "Classify the user's utterance into one intent and return strict JSON only.\n"
        "Valid intents: note_capture, desk_question, resume_context, daily_summary, open_chat, control_command, status_query, unknown.\n"
        "Return keys: intent, confidence, reply_mode, normalized_text, reason.\n"
        "reply_mode must be direct or needs_followup.\n"
        f"Conversation active: {str(conversation_active).lower()}\n"
        f"Utterance:\n{transcript.strip()}"
    )


def build_open_chat_prompt(*, conversation_context: str, user_text: str) -> str:
    return (
        "You are Omni, a concise local desktop work assistant.\n"
        "Reply in at most 4 short sentences. Stay task-oriented.\n"
        "Ask a follow-up question only if required to continue the task.\n"
        f"Conversation context:\n{conversation_context.strip()}\n"
        f"User message:\n{user_text.strip()}"
    )
