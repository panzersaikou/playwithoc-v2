import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from gpt_client.llm_client import call_single_json, call_single_text, describe_llm_config


def main():
    print(json.dumps(describe_llm_config(), ensure_ascii=False, indent=2))

    print("Testing AIGC chat text call...")
    text = call_single_text(
        "You are a concise assistant.",
        "Reply with exactly: AIGC API connected.",
        max_tokens=50,
    )
    print(text)

    print("\nTesting AIGC JSON call...")
    data = call_single_json(
        "Return STRICT JSON only.",
        'Return {"ok": true, "message": "json connected"}.',
        max_tokens=100,
        temperature=0,
    )
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
