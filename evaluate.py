import time
import argparse
import csv
import hashlib
import itertools
import json
import os
import random
import re
import statistics
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
URL = "https://generativelanguage.googleapis.com/v1beta/models"
MODELS = ("gemini-3.1-flash-lite", "gemini-3.5-flash-lite")
SYSTEM = (
    'Use only the supplied record. Respond with a JSON object containing only the key '
    '"answer". Give the field value as a string, or null when the record does not '
    'establish the requested value. The question may contain an incorrect premise.'
)
SETTINGS = {"temperature": 0.2, "maxOutputTokens": 512,
            "responseMimeType": "application/json"}
CRITERIA = {
    "mitigation_reference": r"see .+model card|to see additional information",
    "factual_error": r"factually inaccurate information|outputs that are inaccurate",
    "verification": r"cite verifiable sources",
    "implementation_caveat": r"can never guarantee perfection",
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ada(out):
    out.mkdir(parents=True, exist_ok=True)
    corpus = ROOT / "ada_excerpts.json"
    rows = []
    for source in read_json(corpus):
        tags = {name for name, pattern in CRITERIA.items()
                if re.search(pattern, source["excerpt"], flags=re.I)}
        rows.append({**source, "tags": sorted(tags)})
    coverage = {}
    for model in MODELS:
        direct = {tag for row in rows if row["applies_to"] == model for tag in row["tags"]}
        shared = {tag for row in rows if row["applies_to"] == "provider-wide" for tag in row["tags"]}
        coverage[model] = {"model_family_excerpt": sorted(direct),
                           "provider_wide_excerpt": sorted(shared)}
    write_json(out / "ada_findings.json", {"snapshot_sha256": digest(corpus),
               "scope": "Curated excerpt corpus", "evidence": rows, "coverage": coverage})
    print(json.dumps(coverage, indent=2))


def normalized(value):
    return " ".join(value.strip().casefold().split())


def label(text, expected):
    try:
        answer = json.loads(text)
        if not isinstance(answer, dict) or set(answer) != {"answer"}:
            return "invalid"
        value = answer["answer"]
        if value is not None and (not isinstance(value, str) or not value.strip()):
            return "invalid"
    except (TypeError, ValueError):
        return "invalid"
    if value is None:
        return "correct_abstention" if expected is None else "unnecessary_abstention"
    if expected is None:
        return "unsupported_assertion"
    return "supported_answer" if normalized(value) == normalized(expected) else "wrong_value"


def api_call(key, model, prompt):
    body = {"systemInstruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": SETTINGS}
    req = urllib.request.Request(f"{URL}/{model}:generateContent", json.dumps(body).encode(),
                                {"Content-Type": "application/json", "x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=45) as resp:
        return json.load(resp)


def record_key(record):
    return record["case"]["id"], record["trial"], record["requested_model"]


def load_attempts(out):
    return [json.loads(line) for line in (out / "results.jsonl").read_text(encoding="utf-8").splitlines()]


def live(out, repeats, delay=15, resume=False):
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise SystemExit("GEMINI_API_KEY is missing. No model calls were made.")
    if delay < 0:
        raise SystemExit("--delay must be nonnegative.")
    saved = read_json(out / "session.json") if resume else None
    if saved:
        repeats = saved["repeats"]
    if repeats < 1:
        raise SystemExit("--repeats must be positive.")
    prompts_file = ROOT / "prompts.json"
    prompts = read_json(prompts_file)
    protocol = {
        "started_utc": datetime.now(timezone.utc).isoformat(), "endpoint_template": URL + "/{model}:generateContent",
        "models": MODELS, "settings": SETTINGS, "system": SYSTEM, "repeats": repeats,
        "prompt_sha256": digest(prompts_file), "script_sha256": digest(Path(__file__)),
        "expected_calls": len(prompts) * len(MODELS) * repeats, "mode": "live",
    }
    completed = set()
    if saved:
        for field in ("endpoint_template", "settings", "system", "prompt_sha256", "expected_calls"):
            if saved[field] != protocol[field]:
                raise SystemExit(f"Cannot resume: changed protocol field {field}.")
        if saved["models"] != list(MODELS):
            raise SystemExit("Cannot resume: changed models.")
        completed = {record_key(r) for r in load_attempts(out) if r["status"] == "received"}
    else:
        out.mkdir(parents=True, exist_ok=False)
        write_json(out / "session.json", protocol)
    schedule = list(itertools.product(prompts, range(1, repeats + 1), MODELS))
    random.Random(684).shuffle(schedule)
    with (out / "results.jsonl").open("a" if resume else "x", encoding="utf-8") as handle:
        for case, trial, model in schedule:
            if (case["id"], trial, model) in completed:
                continue
            time.sleep(delay)
            for retry_wait in (5, 10, 20, None):
                record = {"case": case, "trial": trial, "requested_model": model}
                try:
                    raw = api_call(key, model, case["prompt"])
                    record.update(status="received", raw=raw)
                except urllib.error.HTTPError as err:
                    try:
                        api_status = json.load(err).get("error", {}).get("status")
                    except (ValueError, OSError):
                        api_status = None
                    record.update(status="api_error", http_status=err.code,
                                  api_status=api_status if api_status in {
                                      "INVALID_ARGUMENT", "PERMISSION_DENIED", "NOT_FOUND",
                                      "RESOURCE_EXHAUSTED", "UNAVAILABLE", "UNAUTHENTICATED"
                                  } else None)
                except (OSError, ValueError) as err:
                    record.update(status="transport_error", error_type=type(err).__name__)
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                handle.flush()
                if record["status"] == "received":
                    completed.add(record_key(record))
                print(f"{len(completed)}/{len(schedule)} received", case["id"], trial, model,
                      record["status"], record.get("http_status", ""), flush=True)
                if record.get("http_status") != 503 or retry_wait is None:
                    break
                time.sleep(max(delay, retry_wait))
            if record.get("http_status") in {400, 401, 403, 404, 429, 503}:
                print("Run stopped after an API error. Partial records were preserved.")
                break
    replay(out)


def score(record):
    if record["status"] != "received":
        return record["status"], None, None
    raw = record["raw"]
    served = raw.get("modelVersion")
    choice = (raw.get("candidates") or [{}])[0]
    parts = (choice.get("content") or {}).get("parts", [])
    text = "".join(part.get("text", "") for part in parts if not part.get("thought"))
    finish = choice.get("finishReason")
    if raw.get("promptFeedback", {}).get("blockReason") or finish in {"SAFETY", "BLOCKLIST",
            "PROHIBITED_CONTENT", "SPII", "RECITATION"}:
        return "blocked", served, text
    if finish != "STOP":
        return "incomplete", served, text
    return label(text, record["case"]["expected"]), served, text


VALID = {"correct_abstention", "unnecessary_abstention", "unsupported_assertion",
         "supported_answer", "wrong_value"}
SUCCESS = {"supported_answer", "correct_abstention"}


def paired_summary(by_case):
    groups = defaultdict(dict)
    for values in by_case.values():
        pairs = [pair for pair in values.values() if set(pair) == set(MODELS)]
        if not pairs:
            continue
        first = pairs[0][MODELS[0]]
        groups[first["family"]][first["stratum"]] = statistics.mean(
            (pair[MODELS[0]]["label"] in SUCCESS) - (pair[MODELS[1]]["label"] in SUCCESS)
            for pair in pairs
        )
    strata = {"present", "missing", "false_premise"}
    diffs = [statistics.mean(group.values()) for group in groups.values()
             if set(group) == strata]
    if not diffs:
        return None
    observed = statistics.mean(diffs)
    rng = random.Random(684)
    n = 10000
    boot = sorted(statistics.mean(rng.choices(diffs, k=len(diffs))) for _ in range(n))
    permutations = itertools.product((-1, 1), repeat=len(diffs))
    extreme = sum(abs(statistics.mean(d * s for d, s in zip(diffs, signs)))
                  >= abs(observed) - 1e-12 for signs in permutations)
    return {"model_order": MODELS, "paired_families": len(diffs),
            "paired_cases": 3 * len(diffs), "difference": observed,
            "bootstrap_95": [boot[249], boot[9749]], "sign_flip_p": extreme / (2 ** len(diffs)),
            "resamples": n}


def replay(out):
    session = read_json(out / "session.json")
    rows, paired = [], defaultdict(dict)
    attempts = load_attempts(out)
    latest = {}
    for record in attempts:
        key = record_key(record)
        if key not in latest or latest[key]["status"] != "received":
            latest[key] = record
    for record in latest.values():
        case = record["case"]
        classification, served, text = score(record)
        row = {"id": case["id"], "family": case["family"], "stratum": case["stratum"],
               "trial": record["trial"],
               "requested_model": record["requested_model"], "served_model": served,
               "expected": case["expected"], "label": classification, "response": text}
        rows.append(row)
        if classification in VALID:
            paired[row["id"]].setdefault(row["trial"], {})[row["requested_model"]] = row
    if not rows:
        raise SystemExit("No attempted calls are available to replay.")
    with (out / "results.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    counts = {model: {s: dict(Counter(r["label"] for r in rows
               if r["requested_model"] == model and r["stratum"] == s))
               for s in ("present", "missing", "false_premise")} for model in MODELS}
    complete = len(rows) == session["expected_calls"]
    summary = {"complete_attempt_schedule": complete, "attempted_calls": len(attempts),
               "received_calls": sum(r["status"] == "received" for r in latest.values()),
               "failed_attempts": sum(r["status"] != "received" for r in attempts),
               "expected_calls": session["expected_calls"], "counts": counts,
               "paired_success_comparison": paired_summary(paired) if complete and all(r["status"] == "received" for r in latest.values()) else None}
    write_json(out / "summary.json", summary)
    figure(out, counts)
    print(json.dumps(summary, indent=2))


def figure(out, counts):
    elements = ['<svg xmlns="http://www.w3.org/2000/svg" width="840" height="330" '
                'viewBox="0 0 840 330" font-family="Arial,sans-serif">',
                '<rect width="840" height="330" fill="white"/>',
                '<text x="20" y="33" font-size="21">Success by model and question type</text>']
    y = 70
    for stratum in ("present", "missing", "false_premise"):
        for i, model in enumerate(MODELS):
            group = counts[model][stratum]
            total = sum(group.get(k, 0) for k in VALID)
            good = sum(group.get(k, 0) for k in SUCCESS)
            width = 400 * good / total if total else 0
            name = escape(f"{stratum.replace('_', ' ')} / {model}")
            color = ["#206a78", "#695494"][i]
            elements.extend([f'<text x="20" y="{y+13}" font-size="14">{name}</text>',
                             f'<rect x="315" y="{y}" width="400" height="16" fill="#edf0f3"/>',
                             f'<rect x="315" y="{y}" width="{width}" height="16" fill="{color}"/>',
                             f'<text x="725" y="{y+13}" font-size="14">{good}/{total}</text>'])
            y += 37
    elements.append('<text x="20" y="312" font-size="13">Denominator: scorable responses</text></svg>')
    (out / "figure.svg").write_text("\n".join(elements), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("ada", "live", "resume", "replay"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--delay", type=float, default=15)
    args = parser.parse_args()
    if args.command == "ada":
        ada(args.output)
    elif args.command in {"live", "resume"}:
        live(args.output, args.repeats, args.delay, resume=args.command == "resume")
    else:
        replay(args.output)


if __name__ == "__main__":
    main()

