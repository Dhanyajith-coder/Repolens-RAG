"""LangChain prompt templates for repository question answering."""

from langchain_core.messages import BaseMessage
from langchain_core.prompts import ChatPromptTemplate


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

Example:
"The login function is defined in src/auth.py, lines 1-8 [C2]. It validates the credentials and creates a session token when authentication succeeds [C1]."
"""


HUMAN_PROMPT = """Repository: {repo_id}

Retrieved context:
{context}

Question:
{question}"""


def build_chat_messages(repo_id: str, question: str, context: str) -> list[BaseMessage]:
    """Render the system and human messages for one repository question."""
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", SYSTEM_PROMPT),
            ("human", HUMAN_PROMPT),
        ]
    )
    return prompt.format_messages(
        repo_id=repo_id or "unknown",
        question=question,
        context=context or "(no relevant code was retrieved)",
    )