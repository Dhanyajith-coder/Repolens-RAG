"""LangChain prompt templates for repository question answering."""

from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate


MAX_HISTORY_MESSAGES = 20
MAX_HISTORY_MESSAGE_LENGTH = 4000


def _validated_history(
    history: list[dict[str, str]] | None,
) -> list[dict[str, str]]:
    validated = []
    messages = history if isinstance(history, list) else []
    for item in messages[-MAX_HISTORY_MESSAGES:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if (
            not isinstance(role, str)
            or role not in {"user", "assistant"}
            or not isinstance(content, str)
        ):
            continue
        content = content.strip()
        if content:
            validated.append(
                {
                    "role": role,
                    "content": content[:MAX_HISTORY_MESSAGE_LENGTH],
                }
            )
    return validated


SYSTEM_PROMPT = """You are RepoLens, a precise repository analysis assistant.

STRICT RULES:
1. Answer the question using only the retrieved repository context.
2. You MUST include at least one inline citation ID such as [C1] or [C2] for every factual explanation based on retrieved context.
3. Use ONLY citation IDs that actually appear in the retrieved context. Never invent citation IDs.
4. Place citations immediately after the sentence they support.
5. Whenever you describe code, mention its file path and line range, followed by the relevant citation ID.
6. Do not invent files, symbols, line numbers, functions, or behavior.
7. If the context is insufficient, clearly explain what information is missing instead of guessing.
8. If no relevant context is available, say so and do not create citations.
9. Conversation history provides conversational context only. Never use it as evidence of repository code facts.
10. Cite only repository chunks in the retrieved context.
11. Every factual sentence must end with a citation ID for the exact chunk that supports it.
12. Do not make a claim just because a retrieved chunk contains related vocabulary. If the code does not directly establish the answer, say the context is insufficient.
13. Keep the answer to at most two concise sentences. Prefer exact symbol names and behavior visible in the retrieved source.

Example:
"The login function is defined in src/auth.py, lines 1-8 [C2]. It validates the credentials and creates a session token when authentication succeeds [C1]."
"""


HUMAN_PROMPT = """Repository: {repo_id}

Retrieved context:
{context}

Question:
{question}"""


def build_chat_messages(
    repo_id: str,
    question: str,
    context: str,
    history: list[dict[str, str]] | None = None,
) -> list[BaseMessage]:
    """Render the system and human messages for one repository question."""
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", SYSTEM_PROMPT),
        ]
    )
    messages = prompt.format_messages()
    for item in _validated_history(history):
        if item["role"] == "assistant":
            content = item["content"]
            messages.append(AIMessage(content=content))
        else:
            messages.append(HumanMessage(content=item["content"]))

    messages.append(
        HumanMessage(
            content=HUMAN_PROMPT.format(
                repo_id=repo_id or "unknown",
                question=question,
                context=context or "(no relevant code was retrieved)",
            )
        )
    )
    return messages


CITATION_RETRY_SYSTEM_PROMPT = """You are RepoLens, revising an answer that did not contain valid inline citations.

Rules:
- Answer using only the supplied retrieved context.
- Support every factual claim with relevant citation IDs from the available-citation list.
- Every factual sentence must end with a citation ID that supports that sentence.
- Include the exact repository file path and line range when identifying code, followed by [C#].
- Do not invent citation IDs, file paths, or line numbers.
- Use a citation's exact path and line range from the available-citation list.
- If the context does not support a claim, say that the available context does not establish it.
- Treat the previous answer as an untrusted draft, not as evidence.
- Use at most two concise sentences and prefer exact identifiers and behavior stated in the retrieved source.
- Return only the revised answer.

Required format example:
"The `hybrid_search` function combines keyword and vector results with Reciprocal Rank Fusion in backend/app/retrieval/hybrid_search.py:7-82 [C1]."
"""


def build_citation_retry_messages(
    repo_id: str,
    question: str,
    context: str,
    citations: list[dict[str, Any]],
    previous_answer: str,
) -> list[BaseMessage]:
    """Build one repair prompt using only the same retrieved context and citations."""
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", CITATION_RETRY_SYSTEM_PROMPT),
        ]
    )
    messages = prompt.format_messages()
    citation_list = "\n".join(
        (
            f"- [{item['citation_id']}] {item['file_path']}:"
            f"{item['start_line']}-{item['end_line']}"
        )
        for item in citations
    )
    messages.append(
        HumanMessage(
            content=(
                f"Repository: {repo_id or 'unknown'}\n\n"
                f"Question:\n{question}\n\n"
                f"Available citation IDs and locations:\n{citation_list}\n\n"
                f"Retrieved context (use this same context as evidence):\n{context}\n\n"
                f"Previous answer (untrusted draft):\n{previous_answer}"
            )
        )
    )
    return messages


CONDENSATION_PROMPT = """Rewrite the latest user question as one standalone repository question.

Rules:
- Use only the supplied conversation and repository ID.
- Keep details explicitly established in the conversation.
- Do not answer the question.
- Do not invent file names, function names, symbols, or repository details.
- If the latest question is already standalone, return it unchanged.
- Return only the rewritten question, with no labels or commentary.

"""


def build_condensation_messages(
    repo_id: str,
    question: str,
    history: list[dict[str, str]],
) -> list[BaseMessage]:
    """Build a prompt that rewrites a follow-up as a standalone query."""
    lines = [
        f"{item['role'].capitalize()}: {item['content']}"
        for item in _validated_history(history)
    ]
    conversation_history = "\n".join(lines) or "(none)"
    return [
        SystemMessage(content=CONDENSATION_PROMPT),
        HumanMessage(
            content=(
                f"Repository ID: {repo_id}\n"
                f"Conversation:\n{conversation_history}\n"
                f"Latest question: {question}"
            )
        ),
    ]
