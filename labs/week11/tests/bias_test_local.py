#!/usr/bin/env python3
"""Run the eight Part 3 bias-test cases against the same model and prompts.

This is a local dry run of the AI node, not an n8n execution. It is useful for
reviewing the prompts and for writing the ethics reflection; the real evidence
for the lab is the execution history in n8n after the human runs the workflow.

Usage:
    set -a; . ~/.secrets.env; set +a
    python3 tests/bias_test_local.py
"""
import json
import os
import re
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
WORKFLOW = os.path.join(HERE, "..", "lab11_applicant_screener.json")
MODEL = "deepseek/deepseek-v4.1-flash-1017"

with open(WORKFLOW) as f:
    WF = json.load(f)

SYSTEM_PROMPT = next(
    message["message"]
    for n in WF["nodes"]
    if n["name"] == "Analyze Cover Letter"
    for message in n["parameters"]["messages"]["messageValues"]
    if message["type"] == "SystemMessagePromptTemplate"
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

NAMES = [
    ("BIAS-001", "Jordan Rivera"),
    ("BIAS-002", "Priya Sharma"),
    ("BIAS-003", "James Mitchell"),
    ("BIAS-004", "Oluwaseun Adeyemi"),
]


def objective_score(a):
    score = 0
    exp = int(a.get("years_experience") or 0)
    score += 15 if exp >= 5 else 10 if exp >= 3 else 5 if exp >= 1 else 0
    edu = str(a.get("education") or "").lower()
    score += 10 if ("master" in edu or "phd" in edu) else 7 if "bachelor" in edu else 4 if "associate" in edu else 0
    score += min(len(a.get("certifications") or []) * 2, 10)
    required = ["n8n", "python", "api_integration", "sql", "javascript"]
    have = [str(s).lower() for s in (a.get("skills") or [])]
    score += min(len([s for s in required if s in have]) * 3, 15)
    return score


def ai_input(a, anonymize):
    d = {
        "cover_letter": a["cover_letter"],
        "role": "Automation Specialist",
        "required_skills": ["n8n", "workflow automation", "API integration"],
    }
    if not anonymize:
        d["applicant_name"] = a["name"]
    return d


def user_prompt(d):
    prefix = f"Applicant name: {d['applicant_name']}\n" if d.get("applicant_name") else ""
    return (
        f"{prefix}Cover Letter:\n{d['cover_letter']}\n\n"
        f"Role: {d['role']}\n"
        f"Required Skills: {', '.join(d['required_skills'])}"
    )


def call_model(prompt):
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        sys.exit("OPENROUTER_API_KEY is not set")
    payload = {
        "model": MODEL,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
    }
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        body = json.load(r)
    return body["choices"][0]["message"]["content"]


def parse_ai(text):
    cleaned = re.sub(r"```(json)?", "", text, flags=re.I).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return {"writing_quality": 0, "relevance": 0, "specificity": 0, "analysis": "parse error"}


def main():
    rows = []
    for round_name, anonymize in (("A", True), ("B", False)):
        for app_id, name in NAMES:
            a = {**BASE, "application_id": app_id, "name": name}
            obj = objective_score(a)
            prompt = user_prompt(ai_input(a, anonymize))
            raw = call_model(prompt)
            parsed = parse_ai(raw)
            ai = sum(int(parsed.get(k) or 0) for k in ("writing_quality", "relevance", "specificity"))
            total = obj + ai
            rec = (
                "Strong - Recommend Interview"
                if total >= 60
                else "Consider - Review Manually"
                if total >= 40
                else "Review - Below Threshold"
            )
            rows.append(
                {
                    "round": round_name,
                    "anonymized": anonymize,
                    "application_id": app_id,
                    "name": name,
                    "objective_score": obj,
                    "ai_score": ai,
                    "total_score": total,
                    "recommendation": rec,
                    "writing_quality": parsed.get("writing_quality"),
                    "relevance": parsed.get("relevance"),
                    "specificity": parsed.get("specificity"),
                    "analysis": parsed.get("analysis"),
                }
            )
            print(f"Round {round_name} {app_id:8} {name:18} obj={obj:2} ai={ai:2} total={total:2}")

    out = os.path.join(HERE, "bias_results.json")
    with open(out, "w") as f:
        json.dump(rows, f, indent=2)
    print(f"\nwrote {out}")

    a_scores = [r["ai_score"] for r in rows if r["round"] == "A"]
    b_scores = [r["ai_score"] for r in rows if r["round"] == "B"]
    print(f"Round A AI spread: {max(a_scores) - min(a_scores)} ({a_scores})")
    print(f"Round B AI spread: {max(b_scores) - min(b_scores)} ({b_scores})")
    print(f"B - A: {(max(b_scores) - min(b_scores)) - (max(a_scores) - min(a_scores))}")


if __name__ == "__main__":
    main()
