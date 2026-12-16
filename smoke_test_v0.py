import json
import logging
import os
import time
import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError, ConnectTimeoutError, ReadTimeoutError
from pydantic import BaseModel, Field, ValidationError

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("rra-smoke-test")

REGION = os.getenv("AWS_REGION", "ap-south-1")
MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "apac.amazon.nova-lite-v1:0")

INPUT_COST_PER_1M = 1.10
OUTPUT_COST_PER_1M = 5.50


class Claim(BaseModel):
    api_name: str
    adverse_reaction: str
    affected_route: str | None = None
    dosage_form: str | None = None
    action_required: str
    quote: str = Field(min_length=1)
    page: int = Field(ge=1)


class ExtractionResult(BaseModel):
    source_type: str  # order | recommendation | safety_alert | other
    claims: list[Claim]


SYSTEM_PROMPT_V0 = """
You extract structured drug-safety claims from Indian regulatory notices (CDSCO/IPC/PvPI).
The input text contains page markers like [PAGE 1], [PAGE 2].

Return ONLY raw JSON with this exact structure (no markdown fences, no commentary):
{
  "source_type": "order" | "recommendation" | "safety_alert" | "other",
  "claims": [
    {
      "api_name": "string",
      "adverse_reaction": "string",
      "affected_route": "string or null if not explicitly stated",
      "dosage_form": "string or null if not explicitly stated",
      "action_required": "string",
      "quote": "exact verbatim sentence from the notice supporting this claim",
      "page": 1
    }
  ]
}

Rules:
- Never guess affected_route or dosage_form if not explicitly written; use null.
- Every claim must include the exact verbatim quote and its 1-based page number.
- If the notice has no drug safety claims, return an empty claims list [].
""".strip()

HAND_MADE_EXAMPLES = [
    {
        "id": "ex1_cdsco_order_carbimazole",
        "text": (
            "[PAGE 1]\n"
            "CDSCO Safety Order (Ref: CDSCO/SYN/2026/001, 17 Feb 2026): Following PvPI "
            "signal review, Carbimazole tablets have been linked to cases of Agranulocytosis.\n"
            "[PAGE 2]\n"
            "All Marketing Authorization Holders of Carbimazole tablets are directed to "
            "update the Package Insert to include Agranulocytosis as a serious adverse reaction within 30 days."
        ),
    },
    {
        "id": "ex2_pvpi_alert_vancomycin_missing_scope",
        "text": (
            "[PAGE 1]\n"
            "IPC-PvPI Drug Safety Alert (Ref: PVPI/SYN/2026/014, 02 Mar 2026): Healthcare "
            "professionals are alerted to monitor patients receiving Vancomycin for "
            "Drug Reaction with Eosinophilia and Systemic Symptoms (DRESS). "
            "Suspected reactions should be reported to PvPI."
        ),
    },
    {
        "id": "ex3_cdsco_rec_multi_claim",
        "text": (
            "[PAGE 1]\n"
            "CDSCO Recommendation (Ref: CDSCO/SYN/2026/022, 10 Mar 2026): Based on SEC review, "
            "manufacturers of Azithromycin oral tablets are recommended to add QT prolongation "
            "to the warnings section of the prescribing information.\n"
            "[PAGE 2]\n"
            "Additionally, manufacturers of Metformin extended-release tablets are recommended "
            "to update package inserts with a warning on Vitamin B12 deficiency during long-term use."
        ),
    },
]


def calc_cost_usd(in_tokens: int, out_tokens: int) -> float:
    return (in_tokens / 1_000_000) * INPUT_COST_PER_1M + (out_tokens / 1_000_000) * OUTPUT_COST_PER_1M


def extract_notice(client, notice_id: str, text: str) -> dict:
    messages = [{"role": "user", "content": [{"text": text}]}]
    total_ms = 0.0
    total_in = 0
    total_out = 0

    for attempt in (1, 2):
        start = time.perf_counter()
        try:
            res = client.converse(
                modelId=MODEL_ID,
                system=[{"text": SYSTEM_PROMPT_V0}],
                messages=messages,
                inferenceConfig={"temperature": 0.0, "maxTokens": 600},
            )
        except (ReadTimeoutError, ConnectTimeoutError) as err:
            log.error("[%s] Timeout on attempt %d: %s", notice_id, attempt, err)
            raise
        except (ClientError, BotoCoreError) as err:
            log.error("[%s] AWS error on attempt %d: %s", notice_id, attempt, err)
            raise

        ms = (time.perf_counter() - start) * 1000
        usage = res.get("usage", {})
        in_tok = usage.get("inputTokens", 0)
        out_tok = usage.get("outputTokens", 0)

        total_ms += ms
        total_in += in_tok
        total_out += out_tok

        raw = res["output"]["message"]["content"][0]["text"].strip()
        cleaned = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()

        try:
            parsed = ExtractionResult.model_validate(json.loads(cleaned))
            cost = calc_cost_usd(total_in, total_out)
            log.info(
                "[%s] OK (attempt %d) | %.0f ms | in=%d out=%d | $%.6f",
                notice_id, attempt, total_ms, total_in, total_out, cost,
            )
            return {
                "notice_id": notice_id,
                "attempts": attempt,
                "latency_ms": round(total_ms, 1),
                "input_tokens": total_in,
                "output_tokens": total_out,
                "cost_usd": round(cost, 6),
                "extraction": parsed.model_dump(),
            }
        except (json.JSONDecodeError, ValidationError) as err:
            log.warning("[%s] Validation failed on attempt %d: %s", notice_id, attempt, err)
            if attempt == 2:
                raise
            messages.append({"role": "assistant", "content": [{"text": raw}]})
            messages.append({
                "role": "user",
                "content": [{"text": f"Fix this validation error and return ONLY raw JSON: {err}"}],
            })


if __name__ == "__main__":
    client = boto3.client(
        "bedrock-runtime",
        region_name=REGION,
        config=Config(connect_timeout=5, read_timeout=15, retries={"max_attempts": 1}),
    )

    results = []
    for ex in HAND_MADE_EXAMPLES:
        results.append(extract_notice(client, ex["id"], ex["text"]))

    print("\n--- SUMMARY ---")
    for r in results:
        print(
            f"{r['notice_id']:40s} | {r['latency_ms']:6.1f} ms | "
            f"in={r['input_tokens']:3d} out={r['output_tokens']:3d} | "
            f"${r['cost_usd']:.6f} | claims={len(r['extraction']['claims'])}"
        )

    print("\n--- FULL OUTPUT ---")
    print(json.dumps(results, indent=2))