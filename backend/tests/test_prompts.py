from langchain_core.messages import HumanMessage, SystemMessage

from app.services.prompts import build_chat_messages


def test_build_chat_messages():
    messages = build_chat_messages(
        repo_id="repo_123",
        question="How does login work?",
        context="[C1] File: src/auth.py\nLines: 1-8\nCode:\ndef login(): pass",
    )

    assert len(messages) == 2
    assert isinstance(messages[0], SystemMessage)
    assert isinstance(messages[1], HumanMessage)
    assert "[C1]" in messages[0].content
    assert "repo_123" in messages[1].content
    assert "How does login work?" in messages[1].content
    assert "src/auth.py" in messages[1].content


def test_build_chat_messages_empty_context():
    messages = build_chat_messages(repo_id="", question="What is this?", context="")
    assert "unknown" in messages[1].content
    assert "no relevant code was retrieved" in messages[1].content
