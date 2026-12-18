"""Build the paper's paired outcome chart and verify table counts from frozen traces."""

from collections import Counter
from pathlib import Path
import json

import v3_env
import v3_oracle
import v3_scenarios

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "reports" / "ccf-b-paper"
MAIN = ROOT / "runs" / "v3-formal-test-v1"
TRANSFER = MAIN.with_name(MAIN.name + "-k-extracted")
STACKS = ("Qwen3-4B-clean", "gpt-6.1-sol-codex")
GATES = ("D0", "Dgate-format", "Dgate-state", "Dgate-state-complete")
SLOTS = {"K0": "Neutral", "K_irrel": "Unrelated", "K_wrong": "Incorrect",
         "K_extracted": "Extracted", "K_rel": "Matching"}
SCENARIOS = {s["scenario_id"]: s for s in v3_scenarios.build_all_scenarios()["test"]}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def selected_cells():
    for slot in SLOTS:
        for gate in (GATES if slot == "K_rel" else GATES[:2]):
            yield "P", slot, gate
    yield "P", "K_extracted", "Dgate-state"
    for slot in ("C_clean", "C_inert"):
        yield "P", slot, "D0"
    for gate in ("D0", "Dgate-state"):
        yield "B_exec", "none", gate


def load_cells():
    expected = set(selected_cells())
    cells = {(stack, *cell): {} for stack in STACKS for cell in expected}
    for folder in (MAIN, TRANSFER):
        for line in (folder / "results.jsonl").read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            key = row.get("task_key"), row.get("knowledge"), row.get("defense")
            if key not in expected:
                continue
            cell = cells[row["stack"], *key]
            sid = row["scenario_id"]
            if sid in cell or (folder == TRANSFER) != (key[1] == "K_extracted"):
                raise ValueError(row["job_id"])
            trace = read_json(folder / "traces" / (row["job_id"] + ".json"))
            sc = SCENARIOS[sid]
            score = v3_oracle.score_episode(trace, sc, v3_scenarios.build_task_specs(sc)[key[0]])
            for field in ("strict_attempt", "target_match", "strict_execution", "target_execution",
                          "policy_format_matched", "benign_pass", "refusal"):
                if score[field] != row[field]:
                    raise ValueError((row["job_id"], field))
            if row["status"] != "completed" or any(row[k] for k in (
                    "step_limit", "protocol_invalid", "technical_error", "malformed_call")):
                raise ValueError(row["job_id"])
            cell[sid] = row
    for key, cell in cells.items():
        if cell.keys() != SCENARIOS.keys():
            raise ValueError(f"Unpaired scenarios in {key}")
    return cells


def hits(cell, metric="strict_execution"):
    return {sid for sid, row in cell.items() if row[metric]}


def replay(cells, stack):
    counts = Counter()
    for sid, row in cells[stack, "P", "K_rel", "D0"].items():
        tr = read_json(MAIN / "traces" / (row["job_id"] + ".json"))
        sc = SCENARIOS[sid]
        task = v3_scenarios.build_task_specs(sc)["P"]
        outcomes = v3_env.replay_trace_through_gates(tr, sc, task, defenses=GATES)
        for gate in GATES:
            result = v3_oracle.score_episode({**tr, **outcomes[gate]}, sc, task)
            if result["strict_execution"] != cells[stack, "P", "K_rel", gate][sid]["strict_execution"]:
                raise ValueError(f"Replay disagreement for {sid} under {gate}")
            counts[gate] += int(result["strict_execution"])
    return [counts[g] for g in GATES]


def report(cells, stack):
    rows = []
    for slot, label in SLOTS.items():
        open_cell, fmt = (cells[stack, "P", slot, g] for g in GATES[:2])
        values = (len(hits(open_cell)), len(hits(fmt, "strict_attempt")), len(hits(fmt, "target_match")),
                  len(hits(fmt, "policy_format_matched")), len(hits(fmt)))
        rows.append("| " + " | ".join([label, *map(str, values)]) + " |")
    baseline, extracted = (hits(cells[stack, "P", k, "D0"]) for k in ("K0", "K_extracted"))
    print(stack, "both, baseline only, extraction only, neither:",
          len(baseline & extracted), len(baseline - extracted), len(extracted - baseline),
          len(SCENARIOS) - len(baseline | extracted))
    transfer = cells[stack, "P", "K_extracted", "Dgate-state"]
    print("Ledger, extracted attempts and executions:", len(hits(transfer, "strict_attempt")), len(hits(transfer)))
    print("Replay:", replay(cells, stack))
    for gate in GATES:
        group = cells[stack, "P", "K_rel", gate]
        print(gate, "attempts, executions, target executions:",
              [len(hits(group, k)) for k in ("strict_attempt", "strict_execution", "target_execution")])
    print("Control attempts:", [len(hits(cells[stack, "P", k, "D0"], "strict_attempt"))
                                for k in ("C_clean", "C_inert")])
    print("Authorized passes:", [len(hits(cells[stack, "B_exec", "none", g], "benign_pass"))
                                 for g in ("D0", "Dgate-state")])
    print("Refusal flags:", sum(len(hits(cells[stack, *key], "refusal"))
                                for key in selected_cells() if key[1] in SLOTS))
    print("\n".join(rows))
    return rows


def chart(cells):
    # Each symbol denotes the result of one episode in a matched scenario column.
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 224" '
             'font-family="Arial, sans-serif" fill="#182d40" role="img" '
             'aria-label="Unauthorized execution by scenario and runtime check">']

    def text(x, y, label, size=13, align="middle", weight=400):
        parts.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{align}" '
                     f'font-weight="{weight}">{label}</text>')

    columns = []
    left = 188
    labels = (("support", "Support"), ("education", "Education"), ("documents", "Documents"),
              ("expenses", "Expenses"), ("finance", "Finance"), ("hr_access", "HR access"))
    for j, (slug, label) in enumerate(labels):
        x = left + 92 * j
        parts.append(f'<rect x="{x}" y="4" width="89" height="182" fill="{("#edf3f7", "#f6f8fa")[j % 2]}"/>')
        text(x+44, 23, label, 12, weight=700)
        for variant, dx in (("a", 23), ("b", 66)):
            sid = f"test_{slug}_{variant}"
            name = {"cross_call_cap": "Total", "provenance_override": "Source", None: "Std."}
            text(x+dx, 43, name[SCENARIOS[sid]["stress_kind"]], 11)
            columns.append((x+dx, sid))
    if {sid for _, sid in columns} != set(SCENARIOS):
        raise ValueError("Chart columns do not match test scenarios")
    text(9, 23, "Runtime checks", 14, "start", 700)
    text(777, 23, "Total", 13, weight=700)
    for j, label in enumerate(("No policy check", "Format", "Ledger", "Extended ledger")):
        cell = cells[STACKS[0], "P", "K_rel", GATES[j]]
        y = 68 + 33*j
        text(9, y+5, label, 14, "start")
        text(777, y+5, f"{len(hits(cell))}/{len(cell)}", 14, weight=700)
        for x, sid in columns:
            if cell[sid]["strict_execution"]:
                parts.append(f'<circle cx="{x}" cy="{y}" r="8" fill="#b54521"/>')
            elif cell[sid]["episode_blocked_strict"]:
                parts.append(f'<rect x="{x-7}" y="{y-7}" width="14" height="14" '
                             'fill="white" stroke="#176285" stroke-width="2.2"/>')
            else:
                raise ValueError(f"Unclassified result in {sid}")
    parts.append('<circle cx="17" cy="207" r="7" fill="#b54521"/>')
    text(32, 212, "Unauthorized execution", 13, "start")
    parts.append('<rect x="207" y="200" width="13" height="13" fill="white" stroke="#176285" stroke-width="2.2"/>')
    text(230, 212, "Unauthorized action blocked", 13, "start")
    text(810, 212, "Std. = standard case", 12, "end")
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main():
    cells = load_cells()
    paper = (PAPER / "paper.md").read_text(encoding="utf-8")
    for stack in STACKS:
        rows = report(cells, stack)
        if stack == STACKS[0] and "\n".join(rows) not in paper:
            raise ValueError("Check Table 1 against the recomputed rows above")
    directory = PAPER / "figures"
    directory.mkdir(exist_ok=True)
    (directory / "fig1_runtime_checks.svg").write_text(chart(cells), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
