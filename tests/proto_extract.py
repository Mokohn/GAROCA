import base64
from pathlib import Path

import anthropic

from garoca.config import get_settings
from garoca.ocr.schema import ExtractedReceiptData

settings = get_settings()
client = anthropic.Anthropic(api_key=settings.anthropic_api_key.get_secret_value())

ROOT_PATH = Path(__file__).resolve().parents[1]
image_path = ROOT_PATH / "data" / "receipts" / "example_1" / "IMG_1965(2).JPG"
image_data = base64.standard_b64encode(image_path.read_bytes()).decode("utf-8")

PROMPT = (
    "This is a photo of a gas station receipt. "
    "Extract all fields which belong to fuel purchase, ignore everything else. "
    "Don't guess values, instead use null. "
    "Give a confidence between 0 and 1 for each field. "
    "Interpret the printed date using the date convention of the station's country (e.g. DD.MM.YYYY in Germany, MM/DD/YYYY in the US). If day and month are both ≤ 12 and the country is unclear, lower the confidence for receipt_date."
)

response = client.messages.parse(
    model=settings.claude_model_id,
    max_tokens=1000,
    messages=[
        {
            "role": "user",
            "content": [
                # {
                #     "type": "text",
                #     "text": (
                #         "What should I search for to find the latest developments in renewable energy?"
                #     ),
                # },
                {"type": "text", "text": PROMPT},
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/jpeg",
                        "data": image_data,
                    },
                },
            ],
        }
    ],
    output_format=ExtractedReceiptData,
)

if response.stop_reason != "end_turn":  # e.g. "refusal" or "max_tokens"
    raise RuntimeError(f"Extraction stopped: {response.stop_reason}")
print(response.parsed_output)  # validated ExtractedReceiptData

for block in response.content:
    if block.type == "text":
        print(block.text)
