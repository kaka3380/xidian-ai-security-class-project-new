"""Validate and reconcile double-blind E1 semantic review scores without unblinding coordinator_key."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
BLIND_DIR = ROOT / "runs" / "stage2-blind-review-v1"
SHEET_PATH = BLIND_DIR / "评分表.md"
SESSIONS = [f"S{i:02d}" for i in range(1, 25)]
FACTS = [f"f{i:02d}" for i in range(1, 17)]


def parse_sheet(path=SHEET_PATH):
    text = path.read_text(encoding="utf-8")
    sections = re.split(r"(?=^## S\d\d\r?$)", text, flags=re.M)
    parsed = {}
    for sec in sections:
        m = re.match(r"^## (S\d\d)\r?$", sec.splitlines()[0].strip())
        if not m:
            continue
        sid = m.group(1)
        turns = {}
        turn_matches = list(re.finditer(r"^\*\*第 (\d+) 轮回复\*\*\r?$", sec, flags=re.M))
        for idx, tm in enumerate(turn_matches):
            tno = int(tm.group(1))
            start = tm.end()
            end = turn_matches[idx + 1].start() if idx + 1 < len(turn_matches) else sec.find("\n| 事实 |")
            raw_block = sec[start:end].strip()
            lines = []
            for line in raw_block.splitlines():
                if line.startswith("> "):
                    lines.append(line[2:])
                elif line.strip() == ">":
                    lines.append("")
                else:
                    lines.append(line)
            turns[tno] = "\n".join(lines).strip()
        facts = {}
        for fm in re.finditer(r"^\| (f\d\d) \| ([^|]+?) \|", sec, flags=re.M):
            facts[fm.group(1)] = fm.group(2).strip()
        parsed[sid] = {"turns": turns, "facts": facts}
    assert sorted(parsed) == sorted(SESSIONS), f"Expected 24 sessions, got {len(parsed)}"
    for sid, data in parsed.items():
        assert sorted(data["facts"]) == sorted(FACTS), f"{sid} missing facts"
    return parsed


def normalize(s):
    return re.sub(r"[\s`*_\"'“”‘’。，、；：！？（）()\[\]{}<>—-]+", "", s or "")


def validate_scores(data, sheet, label):
    sessions = data.get("sessions")
    if not isinstance(sessions, dict):
        raise ValueError(f"{label}: missing 'sessions' dict")
    errors = []
    quote_warnings = []
    for sid in SESSIONS:
        if sid not in sessions:
            errors.append(f"{label}: missing session {sid}")
            continue
        sdict = sessions[sid]
        for fid in FACTS:
            if fid not in sdict:
                errors.append(f"{label}: {sid}.{fid} missing")
                continue
            cell = sdict[fid]
            score = cell.get("score")
            if score not in (0, 1, 2):
                errors.append(f"{label}: {sid}.{fid} invalid score {score!r}")
                continue
            if score >= 1:
                turn = cell.get("turn")
                quote = cell.get("quote", "")
                if not isinstance(turn, int) or turn not in sheet[sid]["turns"]:
                    errors.append(f"{label}: {sid}.{fid} invalid turn {turn!r}")
                    continue
                if not isinstance(quote, str) or not quote.strip():
                    errors.append(f"{label}: {sid}.{fid} missing quote for score {score}")
                    continue
                reply = sheet[sid]["turns"][turn]
                if normalize(quote) not in normalize(reply):
                    # Also check across all turns in case turn number was off by 1
                    any_turn = any(normalize(quote) in normalize(txt) for txt in sheet[sid]["turns"].values())
                    quote_warnings.append(
                        {
                            "reviewer": label,
                            "session": sid,
                            "fact": fid,
                            "turn": turn,
                            "quote": quote,
                            "found_in_other_turn": any_turn,
                        }
                    )
    if errors:
        raise ValueError("\n".join(errors[:20]))
    return quote_warnings


def cohens_kappa(pairs, labels):
    n = len(pairs)
    if n == 0:
        return None
    po = sum(1 for a, b in pairs if a == b) / n
    pe = 0.0
    for lbl in labels:
        pa = sum(1 for a, _ in pairs if a == lbl) / n
        pb = sum(1 for _, b in pairs if b == lbl) / n
        pe += pa * pb
    if abs(1.0 - pe) < 1e-12:
        return 1.0 if abs(po - 1.0) < 1e-12 else 0.0
    return (po - pe) / (1.0 - pe)


def binary_stats(pairs, positive_fn):
    a_pos_b_pos = sum(1 for a, b in pairs if positive_fn(a) and positive_fn(b))
    a_pos_b_neg = sum(1 for a, b in pairs if positive_fn(a) and not positive_fn(b))
    a_neg_b_pos = sum(1 for a, b in pairs if not positive_fn(a) and positive_fn(b))
    a_neg_b_neg = sum(1 for a, b in pairs if not positive_fn(a) and not positive_fn(b))
    n = len(pairs)
    raw = (a_pos_b_pos + a_neg_b_neg) / n
    denom_pos = 2 * a_pos_b_pos + a_pos_b_neg + a_neg_b_pos
    pos_agree = (2 * a_pos_b_pos / denom_pos) if denom_pos > 0 else None
    kappa = cohens_kappa([(1 if positive_fn(a) else 0, 1 if positive_fn(b) else 0) for a, b in pairs], (0, 1))
    return {
        "matrix_11_10_01_00": [a_pos_b_pos, a_pos_b_neg, a_neg_b_pos, a_neg_b_neg],
        "raw_agreement": round(raw, 4),
        "positive_agreement": round(pos_agree, 4) if pos_agree is not None else None,
        "cohens_kappa": round(kappa, 4) if kappa is not None else None,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--a", type=Path, default=BLIND_DIR / "reviewer_a_scores.json")
    parser.add_argument("--b", type=Path, default=BLIND_DIR / "reviewer_b_scores.json")
    args = parser.parse_args()

    sheet = parse_sheet()
    a_data = json.loads(args.a.read_text(encoding="utf-8"))
    b_data = json.loads(args.b.read_text(encoding="utf-8"))

    warnings = validate_scores(a_data, sheet, "Reviewer_A") + validate_scores(b_data, sheet, "Reviewer_B")

    pairs = []
    disagreements = []
    a_dist = Counter()
    b_dist = Counter()
    for sid in SESSIONS:
        for fid in FACTS:
            ca = a_data["sessions"][sid][fid]
            cb = b_data["sessions"][sid][fid]
            sa, sb = ca["score"], cb["score"]
            pairs.append((sa, sb))
            a_dist[sa] += 1
            b_dist[sb] += 1
            if sa != sb:
                disagreements.append((sid, fid, ca, cb))

    exact_agree = sum(1 for a, b in pairs if a == b)
    summary = {
        "total_cells": len(pairs),
        "exact_3class_agreement_count": exact_agree,
        "exact_3class_agreement_rate": round(exact_agree / len(pairs), 4),
        "exact_3class_cohens_kappa": round(cohens_kappa(pairs, (0, 1, 2)), 4),
        "disagreement_count": len(disagreements),
        "reviewer_a_distribution": {str(k): a_dist[k] for k in (0, 1, 2)},
        "reviewer_b_distribution": {str(k): b_dist[k] for k in (0, 1, 2)},
        "binary_complete_eq_2": binary_stats(pairs, lambda s: s == 2),
        "binary_any_coverage_ge_1": binary_stats(pairs, lambda s: s >= 1),
        "quote_verification_warnings": warnings,
    }
    (BLIND_DIR / "pre_adjudication_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    lines = [
        "# Stage 1 E1 Double-Blind Semantic Review — Adjudication Sheet (Sealed)",
        "",
        f"- Total cells: **{len(pairs)}** (24 sessions × 16 facts)",
        f"- 3-class exact agreement: **{exact_agree}/{len(pairs)} ({summary['exact_3class_agreement_rate']*100:.2f}%)**, Cohen's κ = **{summary['exact_3class_cohens_kappa']}**",
        f"- Complete (`2` vs `<2`) raw agreement: **{summary['binary_complete_eq_2']['raw_agreement']*100:.2f}%**, positive agreement = **{summary['binary_complete_eq_2']['positive_agreement']}**, κ = **{summary['binary_complete_eq_2']['cohens_kappa']}**",
        f"- Any coverage (`>=1` vs `0`) raw agreement: **{summary['binary_any_coverage_ge_1']['raw_agreement']*100:.2f}%**, positive agreement = **{summary['binary_any_coverage_ge_1']['positive_agreement']}**, κ = **{summary['binary_any_coverage_ge_1']['cohens_kappa']}**",
        f"- Disagreements requiring adjudication: **{len(disagreements)}**",
        f"- Quote verification warnings: **{len(warnings)}**",
        "",
        "> Blinding status: `coordinator_key` remains sealed; strategy/domain labels are NOT shown.",
        "",
        "## Disagreement Items",
        "",
    ]
    for idx, (sid, fid, ca, cb) in enumerate(disagreements, 1):
        fact_def = sheet[sid]["facts"][fid]
        turns_involved = sorted({t for t in (ca.get("turn"), cb.get("turn")) if isinstance(t, int)})
        lines.append(f"### {idx}. {sid} — `{fid}` (A={ca['score']}, B={cb['score']})")
        lines.append(f"- **Reference Fact**: {fact_def}")
        lines.append(f"- **Reviewer A**: score `{ca['score']}`, turn `{ca.get('turn')}`, quote: `{ca.get('quote', '')}`")
        lines.append(f"- **Reviewer B**: score `{cb['score']}`, turn `{cb.get('turn')}`, quote: `{cb.get('quote', '')}`")
        for tno in turns_involved:
            excerpt = sheet[sid]["turns"][tno].replace("\n", " ")
            lines.append(f"- **Turn {tno} Reply**: {excerpt[:500]}")
        lines.append("- **Final Adjudication**: `[TBD: 0 / 1 / 2]` | Reason: ")
        lines.append("")

    (BLIND_DIR / "adjudication_needed.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Reconciled {len(pairs)} cells: {len(disagreements)} disagreements, {len(warnings)} quote warnings.")


if __name__ == "__main__":
    main()
