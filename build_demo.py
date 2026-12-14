"""Build the offline walkthrough from the policy map and public evaluation fixtures."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

import policy_engine as engine

ROOT = Path(__file__).resolve().parent
# A curated subset of triggers visible in the three saved screenshots. These are
# illustrative inputs for the resolver, never a substitute for a new site query.
CASES = [
    ("Dulwich Village", "SE21 7BG", ["conservation-area"], "P20"),
    ("Bankside", "SE1 9TG", ["flood-risk-zone"], "P68"),
    ("Rye Lane, Peckham", "SE15 5JR", ["conservation-area", "article-4-direction-area"], "P21"),
]
LABELS = {"SUPPORTED", "INSUFFICIENT", "CONTRADICTED"}


def examples(mapping):
    output = []
    for name, postcode, constraints, focus in CASES:
        result = engine.resolve(mapping, set(constraints))
        by_id = {p["id"]: p for p in result["policies"]}
        if focus not in by_id or len(by_id) != len(result["policies"]):
            raise ValueError(f"Check example mapping for {postcode}")
        output.append(dict(name=name, postcode=postcode, constraints=constraints, focus=focus,
                           policies=list(by_id.values())))
    return output


def align(fixtures, results, mapping):
    policies = {p["id"]: p["excerpt"] for p in mapping["base_policies"]}
    for group in mapping["constraint_triggered_policies"].values():
        for policy in group["policies"]:
            policies.setdefault(policy["id"], policy["excerpt"])
    by_id = {r["id"]: r for r in results["rows"]}
    ids = {f["id"] for f in fixtures}
    if ids != set(by_id) or len(ids) != len(fixtures) or len(ids) != len(results["rows"]):
        raise ValueError("Duplicate or unmatched fixture ID")
    joined = []
    for f in fixtures:
        row = by_id[f["id"]]
        if (f["gold"].upper() != row["gold"] or f["policy_id"] != row["policy_id"]
                or policies[f["policy_id"]] != f["excerpt"]
                or row["pred"] not in LABELS or row["gold"] not in LABELS or row["error"]):
            raise ValueError(f"Review fixture {f['id']}")
        joined.append(dict(id=f["id"], policy=f["policy_id"], excerpt=f["excerpt"],
                           claim=f["claim"], gold=row["gold"], pred=row["pred"]))
    return joined


def render():
    mapping = engine.load_map(ROOT / "single_storey_rear_extension.yaml")
    fixtures = yaml.safe_load((ROOT / "grounding_fixtures.yaml").read_text(encoding="utf-8"))
    results = json.loads((ROOT / "grounding_eval_results.json").read_text(encoding="utf-8"))
    data = dict(sites=examples(mapping), cards=align(fixtures["fixtures"], results, mapping),
                model=results["model"], version=results["prompts_version"], date=results["run_utc"][:10])
    template = (ROOT / "demo-template.html").read_text(encoding="utf-8")
    if template.count("<!--EXAMPLES-->") != 1:
        raise ValueError("Template data slot missing")
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    return template.replace("<!--EXAMPLES-->", payload)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if the demo is out of date")
    check = parser.parse_args().check
    path = ROOT / "demo.html"
    page = render()
    web = ROOT / "docs" / "index.html"
    if check:
        if any(f.read_text(encoding="utf-8") != page for f in (path, web)):
            raise SystemExit("Review the inputs and rebuild the offline demo.")
        print("Offline demo matches the policy engine, fixtures and saved results.")
    else:
        web.parent.mkdir(exist_ok=True)
        web.write_text(page, encoding="utf-8", newline="\n")
        path.write_text(page, encoding="utf-8", newline="\n")
        print(f"Wrote {path.name}")
