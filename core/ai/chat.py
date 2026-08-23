"""Chat completion loop with tool use and multi-provider fallback."""
import logging

from openai import AsyncOpenAI

from core import db
from core.ai.prompts import SYSTEM_PROMPT
from core.ai.providers import (
    EXHAUSTIVE_ERRORS,
    get_client,
    is_exhausted,
    mark_exhausted,
    provider_model_chain,
)
from core.ai.tools import TOOLS, execute_tool_call
from core.config import HISTORY_LIMIT, LLM_MAX_TOKENS, LLM_TEMPERATURE, MAX_TOOL_ROUNDS
from core.services.memories import prompt_block

logger = logging.getLogger(__name__)


def _msg_text(content) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            str(part.get("text", "")) for part in content if isinstance(part, dict)
        )
    return str(content)


async def _chat_attempt(
    client: AsyncOpenAI, model: str, messages: list[dict], user: dict
) -> tuple[str | None, Exception | None]:
    try:
        for _ in range(MAX_TOOL_ROUNDS):
            response = await client.chat.completions.create(
                model=model,
                messages=messages,
                tools=TOOLS,
                max_tokens=LLM_MAX_TOKENS,
                temperature=LLM_TEMPERATURE,
            )
            msg = response.choices[0].message
            if msg.tool_calls:
                messages.append({
                    "role": "assistant",
                    "content": _msg_text(msg.content) or None,
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in msg.tool_calls
                    ],
                })
                for tc in msg.tool_calls:
                    tool_result = await execute_tool_call(user, tc)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": tool_result,
                    })
                continue
            return _msg_text(msg.content), None
        return "I couldn't finish that request. Please try again. 🙀", None
    except Exception as exc:
        return None, exc


async def chat_reply(user: dict, user_message: str) -> str:
    user_id = user["id"]

    system = SYSTEM_PROMPT + prompt_block(user_id)
    messages = [{"role": "system", "content": system}]
    for row in db.get_recent_chat(user_id, HISTORY_LIMIT):
        messages.append({"role": row["role"], "content": row["content"]})
    messages.append({"role": "user", "content": user_message})

    final_text = None
    last_error = None
    for provider, model in await provider_model_chain():
        key = f"{provider['name']}:{model}"
        if is_exhausted(key):
            continue
        # Copy the transcript per attempt so tool-loop mutations from a failed
        # provider (e.g. dangling tool_calls) can't leak into the next retry.
        attempt_messages = [dict(m) for m in messages]
        final_text, last_error = await _chat_attempt(get_client(provider), model, attempt_messages, user)
        if last_error is None:
            break
        if isinstance(last_error, EXHAUSTIVE_ERRORS):
            mark_exhausted(key)
        logger.warning("AI %s/%s failed: %s", provider["name"], model, last_error)

    if final_text is None:
        detail = f" ({last_error})" if last_error else ""
        final_text = f"I couldn't reach the AI service right now{detail}. Please try again later. 🙀"

    if not final_text or not final_text.strip():
        final_text = "Hmm, I got no reply from the model. Try again? 🐾"

    db.add_chat_message(user_id, "user", user_message)
    db.add_chat_message(user_id, "assistant", final_text)
    return final_text
