"""Anthropic SDK wrapper: one receipt image in, validated ExtractedReceiptData out."""

import base64

import anthropic

from garoca.config import get_settings
from garoca.ocr.prompts import SYSTEM_PROMPT, build_user_prompt
from garoca.ocr.schema import ExtractedReceiptData


class ExtractionError(Exception):
    """The model returned no usable extraction (refusal, truncated output, ...)."""


def make_client() -> anthropic.Anthropic:
    settings = get_settings()
    return anthropic.Anthropic(api_key=settings.anthropic_api_key.get_secret_value())


def extract(
    image_bytes: bytes,
    media_type: str,
    *,
    default_country: str | None = None,
    client: anthropic.Anthropic | None = None,
) -> ExtractedReceiptData:
    """Extract fuel purchase data from a receipt image.

    Pass `client` to inject a fake in tests; otherwise a real client is built from settings.
    Raises ExtractionError when the model stops for any reason other than finishing normally;
    SDK errors (anthropic.APIError subclasses) propagate unchanged.
    """
    client = client or make_client()
    image_b64 = base64.standard_b64encode(image_bytes).decode("utf-8")

    response = client.messages.parse(
        model=get_settings().claude_model_id,
        max_tokens=16000,  # room for thinking plus the JSON; a low cap truncates the output
        system=SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": media_type, "data": image_b64},
                    },
                    {"type": "text", "text": build_user_prompt(default_country)},
                ],
            }
        ],
        output_format=ExtractedReceiptData,
    )

    if response.stop_reason != "end_turn":  # e.g. "refusal" or "max_tokens"
        raise ExtractionError(f"Extraction stopped: {response.stop_reason}")
    if response.parsed_output is None:
        raise ExtractionError("Model returned no structured output")
    return response.parsed_output
