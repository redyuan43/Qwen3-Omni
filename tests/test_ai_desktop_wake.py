from ai_desktop_assistant.voice_runtime.wake import strip_wake_prefix


def test_strip_wake_prefix_handles_omni_aliases() -> None:
    hit, text = strip_wake_prefix("omni 帮我总结今天")
    assert hit is True
    assert text == "帮我总结今天"


def test_strip_wake_prefix_handles_chinese_aliases() -> None:
    hit, text = strip_wake_prefix("欧米，记一下下午测电源")
    assert hit is True
    assert text == "记一下下午测电源"


def test_strip_wake_prefix_ignores_non_prefix_mentions() -> None:
    hit, text = strip_wake_prefix("我今天在看 omni 模型效果")
    assert hit is False
    assert text == "我今天在看 omni 模型效果"
