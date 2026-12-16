import json
import os
import time
import boto3
from pydantic import BaseModel, ValidationError

REGION = os.getenv("AWS_REGION", "ap-south-1")
MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "apac.amazon.nova-lite-v1:0")


class NoticeExtraction(BaseModel):
    api_name: str
    adverse_reaction: str
    affected_route: str | None = None
    action_required: str
    source_quote: str


SYSTEM_PROMPT = (
    "Extract drug safety details from Indian regulatory notices. "
    "Return ONLY raw JSON with keys: api_name, adverse_reaction, "
    "affected_route (string or null), action_required, source_quote. "
    "No markdown fences or extra text."
)

SAMPLE_TEXT = (
    "CDSCO Safety Order (17 Feb 2026): Based on PvPI recommendations, "
    "manufacturers of Carbimazole tablets are directed to update package "
    "inserts to include Agranulocytosis as a serious adverse reaction."
)


def run_extraction(text: str) -> NoticeExtraction:
    client = boto3.client("bedrock-runtime", region_name=REGION)
    messages = [{"role": "user", "content": [{"text": text}]}]

    for attempt in (1, 2):
        start = time.perf_counter()
        res = client.converse(
            modelId=MODEL_ID,
            system=[{"text": SYSTEM_PROMPT}],
            messages=messages,
            inferenceConfig={"temperature": 0.0, "maxTokens": 300},
        )
        ms = (time.perf_counter() - start) * 1000
        usage = res.get("usage", {})
        raw = res["output"]["message"]["content"][0]["text"].strip()

        print(
            f"Attempt {attempt} | {ms:.0f} ms | "
            f"in={usage.get('inputTokens')} out={usage.get('outputTokens')} "
            f"total={usage.get('totalTokens')}"
        )

        cleaned = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        try:
            return NoticeExtraction.model_validate(json.loads(cleaned))
        except (json.JSONDecodeError, ValidationError) as err:
            print(f"Validation failed: {err}")
            if attempt == 2:
                raise
            messages.append({"role": "assistant", "content": [{"text": raw}]})
            messages.append({
                "role": "user",
                "content": [{"text": f"Fix this validation error and return ONLY JSON: {err}"}],
            })


if __name__ == "__main__":
    result = run_extraction(SAMPLE_TEXT)
    print(result.model_dump_json(indent=2))