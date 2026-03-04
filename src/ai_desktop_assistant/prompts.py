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
    return text.strip()
