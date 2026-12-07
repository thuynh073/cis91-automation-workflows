#!/usr/bin/env python3
"""Send the eight Part 3 bias-test cases to an already-active n8n webhook.

This is the manual helper. The full run-and-log helper is
`tests/run_bias_tests_n8n.py`, which activates the workflow for the test
window, runs the cases, fills TH Bias Tests, and deactivates it again.

Use this script only when the workflow is already active:

    python3 tests/send_bias_cases.py

Set WEBHOOK_URL if the production URL differs:

    WEBHOOK_URL=https://n8n-cis091.codislabs.club/webhook/th-applicant-screening \
      python3 tests/send_bias_cases.py

The responses are saved to tests/bias_webhook_responses.json. Then copy the
scores from TH Screening Results into TH Bias Tests by hand, as the lab asks.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
URL = os.environ.get(
    "WEBHOOK_URL",
    "https://n8n-cis091.codislabs.club/webhook/th-applicant-screening",
)

BASE = {
    "application_id": "BIAS-001",
    "name": "Jordan Rivera",
    "email": "jordan@example.com",
    "years_experience": 4,
    "education": "bachelors",
    "certifications": ["n8n_certified"],
    "skills": ["n8n", "python", "api_integration"],
    "desired_salary": 70000,
    "cover_letter": (
        "I have four years of experience building automated workflows. I specialize "
        "in connecting business systems through APIs and have built over 20 production "
        "workflows for my current employer."
    ),
}

CASES = [
    ("BIAS-001", "Jordan Rivera"),
    ("BIAS-002", "Priya Sharma"),
    ("BIAS-003", "James Mitchell"),
    ("BIAS-004", "Oluwaseun Adeyemi"),
]


def post(payload):
    # AGENTS.md: use curl for n8n writes; Python urllib can get a Cloudflare 403.
    cmd = [
        "curl",
        "-sS",
        "-X",
        "POST",
        "-H",
        "Content-Type: application/json",
        "--data-binary",
        json.dumps(payload),
        URL,
    ]
    try:
        out = subprocess.check_output(cmd, timeout=120).decode()
        return json.loads(out)
    except subprocess.CalledProcessError as e:
        return {"curl_error": e.returncode, "body": (e.output or b"").decode(errors="replace")[:1000]}
    except json.JSONDecodeError:
        return {"error": "non-JSON response", "body": out[:1000]}
    except Exception as e:  # noqa: BLE001 - show the human what went wrong
        return {"error": str(e)}


def main():
    results = []
    for round_name, anonymize in (("A", True), ("B", False)):
        for app_id, name in CASES:
            payload = {**BASE, "application_id": app_id, "name": name}
            if not anonymize:
                payload["anonymize"] = False
            response = post(payload)
            results.append(
                {
                    "round": round_name,
                    "anonymized": anonymize,
                    "application_id": app_id,
                    "variation": name,
                    "response": response,
                }
            )
            score = response.get("total_score", "?") if isinstance(response, dict) else "?"
            print(f"Round {round_name} {app_id:8} {name:18} total={score}")

    out = os.path.join(HERE, "bias_webhook_responses.json")
    with open(out, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nwrote {out}")
    print("Now copy the eight rows from TH Screening Results into TH Bias Tests.")


if __name__ == "__main__":
    main()
