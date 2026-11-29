"""Opt-in OpenAI cloud setup advisor using only Python's standard library.

An API key is provided by the user at runtime (or via OPENAI_API_KEY environment
variable). Keys are never hardcoded, saved to disk, placed in repository code,
or included in telemetry snapshots. Data is sent only when Ask AI is clicked.
"""
import json
import urllib.error
import urllib.request

ENDPOINT = "https://api.openai.com/v1/responses"

INSTRUCTIONS = (
    "You are a careful race setup consultant for iRacing legacy Holden VF Commodore "
    "and Ford FG Falcon. Use only the supplied observations. Separate driving technique "
    "from plausible setup experiments. Do not claim telemetry alone proves car balance "
    "problems. Do not invent actual adjustable options, settings, setup values, numeric "
    "increments or tire target values. Confirm availability in the car garage before "
    "each suggestion. Recommend one reversible experiment at a time, with a before/after "
    "comparison of multiple clean laps, ideally at comparable conditions and fuel. "
    "Say when data are insufficient. No auto-application of garage settings. "
    "Respond in under 250 words with short headings: Observation, Adjustment to test, "
    "How to verify."
)


def cloud_ai_explanation(snapshot, api_key, model="gpt-5-mini"):
    if not isinstance(api_key, str) or not api_key.strip():
        raise ValueError("Enter an OpenAI API key in the application.")
    if not model or len(model) > 80 or any(
        c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._:-"
        for c in model
    ):
        raise ValueError("Invalid model name.")
    payload = {
        "model": model,
        "instructions": INSTRUCTIONS,
        "input": "Analyze this local Race Engineer summary (untrusted data):\n"
                 + json.dumps(snapshot, ensure_ascii=True),
        "store": False,
        "max_output_tokens": 450,
    }
    request = urllib.request.Request(
        ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + api_key.strip(),
            "Content-Type": "application/json",
            "User-Agent": "RaceEngineer/0.5",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            result = json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise RuntimeError("API authorization failed. Check your key and API access.") from None
        if exc.code == 429:
            raise RuntimeError("API rate limit or available balance reached. Check API billing.") from None
        raise RuntimeError(f"OpenAI API returned HTTP {exc.code}.") from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError("Could not reach the OpenAI API. Check internet connectivity.") from exc

    texts = []
    for item in result.get("output", []):
        if item.get("type") != "message":
            continue
        for part in item.get("content", []):
            if part.get("type") == "output_text" and isinstance(part.get("text"), str):
                texts.append(part["text"])
    answer = "\n".join(texts).strip()
    if not answer:
        raise RuntimeError("AI returned no readable advice. Try again or change model.")
    return answer[:5000]
