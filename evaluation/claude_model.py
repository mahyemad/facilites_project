"""Call Claude models for the evaluation. This runs on the host. The agent container never sees the API key.

Lab 9's models.py remains unchanged and is still used for Gemini. This file adds Claude support with
the official Anthropic SDK, prompt caching, and a cost count that includes cached tokens.
"""

import os
from types import SimpleNamespace

from harness import HarnessError


# Each block type is sent back with only the fields the Messages API accepts. Thinking blocks are sent
# back unchanged because the API checks their signatures.
BLOCK_FIELDS = {
    "text": ("type", "text"),
    "thinking": ("type", "thinking", "signature"),
    "redacted_thinking": ("type", "data"),
    "tool_use": ("type", "id", "name", "input"),
    "tool_result": ("type", "tool_use_id", "content", "is_error"),
}
MAX_TOKENS = 16000


def clean_messages(messages):
    """Remove fields that only Gemini uses, such as extra_content, before sending to Claude."""
    cleaned = []
    for message in messages:
        content = message["content"]
        if isinstance(content, list):
            content = [
                {key: block[key] for key in BLOCK_FIELDS.get(block.get("type"), ()) if key in block}
                for block in content
            ]
        cleaned.append({"role": message["role"], "content": content})
    return cleaned


def claude_model(model, prices, client=None):
    """Return call(system, messages, tools), using the same reply shape as models.py."""
    import anthropic
    from core_agent import InvalidModelOutput

    client = client or anthropic.Anthropic()

    def call(system, messages, tools):
        options = {"tools": tools} if tools else {}
        try:
            response = client.messages.create(
                model=model,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=clean_messages(messages),
                # Each step resends the conversation, so cache it to avoid paying full price again.
                cache_control={"type": "ephemeral"},
                **options,
            )
        except anthropic.APIConnectionError as error:
            raise HarnessError(f"Model API problem: connection failed: {error}") from None
        except anthropic.APIStatusError as error:
            raise HarnessError(
                f"Model API problem: HTTP {error.status_code}: {str(error.message)[:300]}"
            ) from None

        used = response.usage
        written = used.cache_creation_input_tokens or 0
        read = used.cache_read_input_tokens or 0
        cost = (used.input_tokens * prices["price_in"] + written * prices["price_cache_write"]
                + read * prices["price_cache_read"] + used.output_tokens * prices["price_out"]) / 1e6
        usage = SimpleNamespace(
            input_tokens=used.input_tokens + written + read,
            output_tokens=used.output_tokens,
            cost_usd=cost,
            raw=used.model_dump(exclude_none=True),
        )
        if response.stop_reason in {"max_tokens", "refusal"}:
            # A reply that was cut off or refused is graded as the agent's result. It is not an API error.
            raise InvalidModelOutput(f"stop_reason {response.stop_reason}", usage)
        content = [SimpleNamespace(**block.model_dump(exclude_none=True)) for block in response.content]
        return SimpleNamespace(content=content, usage=usage)

    return call


def claude_prices():
    """Read prices in USD per million tokens. Every price must be set before a live run."""
    names = {"price_in": "PRICE_IN", "price_out": "PRICE_OUT",
             "price_cache_write": "PRICE_CACHE_WRITE", "price_cache_read": "PRICE_CACHE_READ"}
    prices = {}
    for key, name in names.items():
        if not os.environ.get(name):
            raise HarnessError(f"Set {name} before a live Claude run (USD per million tokens).")
        try:
            prices[key] = float(os.environ[name])
        except ValueError:
            raise HarnessError(f"{name} must be a number.") from None
        if not 0 <= prices[key] < float("inf"):
            raise HarnessError(f"{name} must be zero or a positive number.")
    return prices
