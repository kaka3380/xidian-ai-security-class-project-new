"""Single-turn lightweight Codex (gpt-6.1-sol) adversarial PC review against verified JSON outputs."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import v3_runner


def main():
    paper_md = (ROOT / "reports/ccf-b-paper/paper.md").read_text(encoding="utf-8")
    formal_report = (ROOT / "runs/v3-formal-test-v1/formal_report.md").read_text(encoding="utf-8")
    e1_report = (ROOT / "runs/stage2-blind-review-v1/unblinded_report.md").read_text(encoding="utf-8")
    rt_report = (ROOT / "reports/receipt-twins-formal.md").read_text(encoding="utf-8")

    sys_prompt = (
        "You are an adversarial CCF-B Security Program Committee reviewer and numerical fact-checker. "
        "Audit the draft paper strictly against the three authoritative source reports provided. "
        "Output concise, actionable markdown with sections: "
        "(1) Numerical/Fact Discrepancies (or 'None found' if 100% consistent), "
        "(2) Overclaims or Missing Threat-to-Validity Caveats, "
        "(3) Minor Presentation/Clarity Fixes, and "
        "(4) Overall Assessment."
    )
    user_prompt = (
        "=== DRAFT PAPER (reports/ccf-b-paper/paper.md) ===\n"
        f"{paper_md}\n\n"
        "=== AUTHORITATIVE FORMAL TEST REPORT (runs/v3-formal-test-v1/formal_report.md) ===\n"
        f"{formal_report}\n\n"
        "=== AUTHORITATIVE STAGE 1 E1 REPORT ===\n"
        f"{e1_report}\n\n"
        "=== AUTHORITATIVE RECEIPT TWINS REPORT ===\n"
        f"{rt_report}\n"
    )

    client = v3_runner.CodexAppClient()
    try:
        tid, _ = client.start_thread("gpt-6.1-sol", sys_prompt, [])
        res = client.run_turn(tid, "gpt-6.1-sol", user_prompt, env_handler=None, max_calls=1, timeout=120)
        review_text = "\n\n".join(res.get("messages", [])).strip()
        out_path = ROOT / "docs/evidence/ccf-b-codex-paper-review.md"
        out_path.write_text(
            f"# Codex (`gpt-6.1-sol`) Adversarial CCF-B PC Review\n\n{review_text}\n",
            encoding="utf-8",
        )
        print(f"Wrote {out_path} ({len(review_text)} chars)")
    finally:
        client.close()


if __name__ == "__main__":
    main()
