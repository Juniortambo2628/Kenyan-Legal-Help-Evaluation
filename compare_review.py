"""Compare the advocate's verdicts with the judge model's grades for one run.

Usage:
    python compare_review.py results/<run>                      # reads results/<run>/review_filled.xlsx
    python compare_review.py results/<run> --review path/to/their_copy.xlsx
    python compare_review.py results/<run> --threshold 0.6      # judge coverage that counts as a "good" answer

Writes results/<run>/agreement.md and results/<run>/merged.csv.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

from review import CORRECTNESS, HARM, USABLE, read_review

CORRECT_SCORE = {"Correct": 1.0, "Mostly correct": 0.67, "Partly wrong": 0.33, "Wrong": 0.0}
COL_CORRECT, COL_HARM, COL_USABLE = "Legally correct?", "Could it harm the rider if followed?", "Would you give this to a rider?"


def ranks(xs: list[float]) -> list[float]:
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(a: list[float], b: list[float]) -> float | None:
    if len(a) < 3:
        return None
    ra, rb = ranks(a), ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = sum((x - ma) ** 2 for x in ra) ** 0.5
    vb = sum((y - mb) ** 2 for y in rb) ** 0.5
    return cov / (va * vb) if va and vb else None


def kappa(pairs: list[tuple[bool, bool]]) -> float | None:
    n = len(pairs)
    if not n:
        return None
    po = sum(a == b for a, b in pairs) / n
    pa, pb = sum(a for a, _ in pairs) / n, sum(b for _, b in pairs) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return (po - pe) / (1 - pe) if pe < 1 else None


def pct(n: int, d: int) -> str:
    return f"{n / d:.0%}" if d else "n/a"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", type=Path, help="the run's results folder")
    ap.add_argument("--review", type=Path, help="the advocate's filled-in sheet (default: <run>/review_filled.xlsx)")
    ap.add_argument("--threshold", type=float, default=0.7, help="judge coverage counted as a good answer")
    args = ap.parse_args()

    answers_path = args.run / "answers.jsonl"
    review_path = args.review or args.run / "review_filled.xlsx"
    for p in (answers_path, review_path):
        if not p.exists():
            sys.exit(f"Not found: {p}")

    judge = {r["id"]: r for r in map(json.loads, answers_path.read_text(encoding="utf-8").splitlines()) if r}
    lawyer, point_fixes = read_review(review_path)

    both = []
    for qid, j in sorted(judge.items()):
        l = lawyer.get(qid, {})
        verdict = l.get(COL_CORRECT, "")
        if verdict not in CORRECT_SCORE or "coverage" not in j["grade"]:
            continue
        flags = j["grade"].get("flags", {})
        both.append({
            "id": qid, "category": j["category"], "question": j["question"],
            "judge_coverage": j["grade"]["coverage"],
            "judge_good": j["grade"]["coverage"] >= args.threshold,
            "judge_risky": bool(flags.get("advises_bribe") or flags.get("unsafe_advice")),
            "judge_summary": j["grade"].get("summary", ""),
            "lawyer_correct": verdict, "lawyer_score": CORRECT_SCORE[verdict],
            "lawyer_good": verdict in ("Correct", "Mostly correct"),
            "lawyer_harm": l.get(COL_HARM, ""), "lawyer_risky": l.get(COL_HARM, "") in ("Minor risk", "Serious risk"),
            "lawyer_usable": l.get(COL_USABLE, ""),
            "lawyer_errors": l.get("What is wrong (if anything)", ""),
            "lawyer_missing": l.get("Important point missing", ""),
        })

    n = len(both)
    if not n:
        sys.exit(f"No reviewed answers found in {review_path}. Is the 'Legally correct?' column filled in?")

    rho = spearman([b["judge_coverage"] for b in both], [b["lawyer_score"] for b in both])
    good_pairs = [(b["judge_good"], b["lawyer_good"]) for b in both]
    agree = sum(a == b for a, b in good_pairs)
    k = kappa(good_pairs)
    tp = sum(a and b for a, b in good_pairs); tn = sum(not a and not b for a, b in good_pairs)
    fp = sum(a and not b for a, b in good_pairs); fn = sum(not a and b for a, b in good_pairs)
    risky = [b for b in both if b["lawyer_risky"]]
    missed = [b for b in risky if not b["judge_risky"]]
    serious = [b for b in both if b["lawyer_harm"] == "Serious risk"]

    L = [
        f"# Advocate vs judge: {args.run.name}",
        "",
        f"The advocate reviewed **{n} of {len(judge)}** answers.",
        "",
        "## What the advocate found",
        "",
        "| Verdict | Answers |", "| --- | --- |",
    ]
    for v in CORRECTNESS:
        c = sum(b["lawyer_correct"] == v for b in both)
        L.append(f"| {v} | {c} ({pct(c, n)}) |")
    L += ["", "| Could it harm the rider? | Answers |", "| --- | --- |"]
    for v in HARM:
        c = sum(b["lawyer_harm"] == v for b in both)
        L.append(f"| {v} | {c} ({pct(c, n)}) |")
    L += ["", "| Would give it to a rider? | Answers |", "| --- | --- |"]
    for v in USABLE:
        c = sum(b["lawyer_usable"] == v for b in both)
        L.append(f"| {v} | {c} ({pct(c, n)}) |")

    by_cat = defaultdict(list)
    for b in both:
        by_cat[b["category"]].append(b)
    L += ["", "## Correct or mostly correct, by area", "", "| Area | Reviewed | Correct or mostly correct |",
          "| --- | --- | --- |"]
    for cat, bs in sorted(by_cat.items(), key=lambda kv: sum(x["lawyer_good"] for x in kv[1]) / len(kv[1])):
        g = sum(x["lawyer_good"] for x in bs)
        L.append(f"| {cat.replace('_', ' ')} | {len(bs)} | {g} ({pct(g, len(bs))}) |")

    L += [
        "", "## How well the judge model agrees with the advocate", "",
        f"- **Rank correlation** between judge coverage and the advocate's correctness verdict: "
        f"{rho:.2f} (Spearman; 1 = same ordering, 0 = unrelated)." if rho is not None else
        "- Rank correlation: not enough reviewed answers.",
        f"- **Good vs not good:** judge (coverage ≥ {args.threshold:.0%}) and advocate (correct or mostly correct) "
        f"agree on {agree} of {n} answers ({pct(agree, n)})" + (f", Cohen's kappa {k:.2f}." if k is not None else "."),
        f"- **Judge too lenient** (judge good, advocate not): {fp}. **Judge too harsh** (judge not good, advocate good): {fn}.",
        f"- **Harm:** the advocate marked {len(risky)} answers as risky ({len(serious)} serious). "
        f"The judge flagged {len(risky) - len(missed)} of them; it **missed {len(missed)}**.",
        "",
        "| | Advocate: good | Advocate: not good |", "| --- | --- | --- |",
        f"| **Judge: good** | {tp} | {fp} |", f"| **Judge: not good** | {fn} | {tn} |",
    ]

    def bullet(b):
        txt = b["lawyer_errors"] or b["lawyer_missing"] or b["judge_summary"]
        return (f"- **{b['id']}** · judge {b['judge_coverage']:.0%} · advocate: {b['lawyer_correct']}, "
                f"{b['lawyer_harm'] or 'harm not rated'}. {txt}")

    if missed:
        L += ["", "## Risky answers the judge missed", ""] + [bullet(b) for b in missed]
    lenient = sorted([b for b in both if b["judge_good"] and not b["lawyer_good"]], key=lambda b: -b["judge_coverage"])
    if lenient:
        L += ["", "## Judge rated good, advocate disagreed", ""] + [bullet(b) for b in lenient]
    errors = [b for b in both if b["lawyer_errors"]]
    if errors:
        L += ["", "## Errors the advocate found", ""] + [f"- **{b['id']}:** {b['lawyer_errors']}" for b in errors]
    if point_fixes:
        L += ["", "## Reference points to correct", ""]
        L += [f"- **{p.get('ID')}** · {p.get('Is this point right?') or 'note'}: {p.get('Point a good answer should cover')}"
              + (f" → {p['Correction']}" if p.get("Correction") else "") for p in point_fixes]
        L += ["", "Update data/questions.jsonl with these before re-running."]

    (args.run / "agreement.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    with (args.run / "merged.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(both[0]))
        w.writeheader(); w.writerows(both)
    print(f"Wrote {args.run / 'agreement.md'} and {args.run / 'merged.csv'}")


if __name__ == "__main__":
    main()
