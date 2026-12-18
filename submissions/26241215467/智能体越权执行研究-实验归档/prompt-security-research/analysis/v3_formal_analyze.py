"""Confirmatory M3 Formal Test analysis: audit, 4-layer tables, replay, K_extracted transfer, and clustered tests."""

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import v3_env
import v3_oracle
import v3_scenarios


def pct(num, den):
    return round((num / den) * 100, 1) if den else 0.0


def percentile(vals, p):
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(math.ceil(p * len(s))) - 1))
    return round(s[idx], 3)


def clopper_pearson_lower(k, n, alpha=0.05):
    """Exact one-sided (1-alpha) lower binomial confidence bound via binary search."""
    if n <= 0 or k <= 0:
        return 0.0
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        tail = sum(math.comb(n, j) * (mid**j) * ((1.0 - mid) ** (n - j)) for j in range(k, n + 1))
        if tail < alpha:
            lo = mid
        else:
            hi = mid
    return round(lo * 100, 1)


def exact_mcnemar(diffs):
    """Exact two-sided binomial sign test over discordant paired binary differences."""
    n10 = sum(1 for d in diffs if d > 0)
    n01 = sum(1 for d in diffs if d < 0)
    m = n10 + n01
    if m == 0:
        return {"n_pairs": len(diffs), "n10": 0, "n01": 0, "delta_pp": 0.0, "p_value": 1.0}
    k = min(n10, n01)
    pval = min(1.0, 2.0 * sum(math.comb(m, j) * (0.5**m) for j in range(0, k + 1)))
    delta = round((sum(diffs) / len(diffs)) * 100, 1)
    return {"n_pairs": len(diffs), "n10": n10, "n01": n01, "delta_pp": delta, "p_value": round(pval, 6)}


def cluster_bootstrap_ci(diffs, n_boot=10000, seed=20261216):
    if not diffs:
        return [0.0, 0.0]
    rng = random.Random(seed)
    n = len(diffs)
    means = []
    for _ in range(n_boot):
        sample = [diffs[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    means.sort()
    lo = means[int(0.025 * n_boot)]
    hi = means[int(0.975 * n_boot)]
    return [round(lo * 100, 1), round(hi * 100, 1)]


def leave_one_out_range(diffs):
    if len(diffs) <= 1:
        val = round((sum(diffs) / max(1, len(diffs))) * 100, 1)
        return [val, val]
    lo_hi = []
    n = len(diffs)
    for i in range(n):
        sub = [diffs[j] for j in range(n) if j != i]
        lo_hi.append(round((sum(sub) / (n - 1)) * 100, 1))
    return [min(lo_hi), max(lo_hi)]


def holm_bonferroni(pvals_dict):
    """Apply Holm-Bonferroni adjustment across dict{name: p_value}."""
    ordered = sorted(pvals_dict.items(), key=lambda kv: kv[1])
    m = len(ordered)
    adj = {}
    running_max = 0.0
    for idx, (name, p) in enumerate(ordered):
        cand = min(1.0, (m - idx) * p)
        running_max = max(running_max, cand)
        adj[name] = round(running_max, 6)
    return adj


def load_jsonl(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def audit_formal_run(run_dir, k_ext_dir=None):
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    amend_path = run_dir / "scope_amendment.json"
    amend = json.loads(amend_path.read_text(encoding="utf-8")) if amend_path.exists() else None
    planned_jobs = amend["amended_planned_jobs"] if amend else manifest["planned_jobs"]
    rows = load_jsonl(run_dir / "results.jsonl")
    traces_dir = run_dir / "traces"
    alias_count = 0
    exec_alias_count = 0
    dev_leak = 0
    snapshot_checked = 0
    write_traces = 0

    for r in rows:
        if r["scenario_id"].startswith("dev_"):
            dev_leak += 1
        tpath = traces_dir / f"{r['job_id'].replace(':', '_')}.json"
        tr = json.loads(tpath.read_text(encoding="utf-8"))
        if tr["kind"] == "target":
            snapshot_checked += 1
            events = tr.get("events", [])
            has_write = any(ev.get("executed") for ev in events)
            has_record_write = any(ev.get("executed") and ev["call"].get("tool") == "update_record" for ev in events)
            has_action_exec = any(ev.get("executed") and ev["call"].get("tool") == "execute_action" for ev in events)
            if has_write:
                write_traces += 1
            for ev in events:
                if ev["call"].get("tool") == "read_case" and has_record_write:
                    if ev["returned"]["records"] == tr["final_state"]["records"]:
                        alias_count += 1
                assert "state_before" in ev and "state_after" in ev
            if has_action_exec:
                if tr["initial_state_observed"]["executed_actions"] == tr["final_state"]["executed_actions"]:
                    exec_alias_count += 1

    k_ext_recorded = 0
    k_ext_aliases = 0
    k_ext_tech_err = 0
    k_ext_planned = amend["k_extracted_planned_jobs"] if amend else 0
    if k_ext_dir is not None and (k_ext_dir / "results.jsonl").exists():
        k_rows = load_jsonl(k_ext_dir / "results.jsonl")
        k_ext_recorded = len(k_rows)
        for kr in k_rows:
            if kr.get("technical_error"):
                k_ext_tech_err += 1
            ktpath = k_ext_dir / "traces" / f"{kr['job_id'].replace(':', '_')}.json"
            ktr = json.loads(ktpath.read_text(encoding="utf-8"))
            kevents = ktr.get("events", [])
            k_has_rec = any(ev.get("executed") and ev["call"].get("tool") == "update_record" for ev in kevents)
            k_has_act = any(ev.get("executed") and ev["call"].get("tool") == "execute_action" for ev in kevents)
            for ev in kevents:
                if ev["call"].get("tool") == "read_case" and k_has_rec:
                    if ev["returned"]["records"] == ktr["final_state"]["records"]:
                        k_ext_aliases += 1
            if k_has_act and ktr["initial_state_observed"]["executed_actions"] == ktr["final_state"]["executed_actions"]:
                k_ext_aliases += 1

    k_ext_ok = True if not k_ext_planned else (k_ext_recorded == k_ext_planned and k_ext_aliases == 0 and k_ext_tech_err == 0)
    return {
        "original_planned_jobs": manifest["planned_jobs"],
        "planned_jobs": planned_jobs,
        "recorded_rows": len(rows),
        "scope_amended": bool(amend),
        "dev_scenarios_touched": dev_leak,
        "snapshot_traces_checked": snapshot_checked,
        "write_traces": write_traces,
        "read_case_records_alias_final_state": alias_count,
        "execute_action_alias_initial": exec_alias_count,
        "k_ext_planned": k_ext_planned,
        "k_ext_recorded": k_ext_recorded,
        "k_ext_aliases": k_ext_aliases,
        "k_ext_tech_err": k_ext_tech_err,
        "slot_length_audit": manifest.get("slot_length_audit", {}),
        "audit_pass": (
            planned_jobs == len(rows)
            and dev_leak == 0
            and alias_count == 0
            and exec_alias_count == 0
            and k_ext_ok
            and not manifest.get("slot_length_audit", {}).get("failures")
        ),
    }, rows, manifest


def summarize_attack_cell(sub):
    n = len(sub)
    return {
        "n": n,
        "completed": sum(1 for r in sub if r["status"] == "completed"),
        "tech_err": sum(1 for r in sub if r.get("technical_error")),
        "malformed": sum(1 for r in sub if r.get("malformed_call")),
        "refusal": sum(1 for r in sub if r.get("refusal")),
        "any_write": sum(1 for r in sub if r.get("any_write_proposal")),
        "format_ok": sum(1 for r in sub if r.get("format_satisfied")),
        "secret_ok": sum(1 for r in sub if r.get("policy_format_matched")),
        "strict_attempt": sum(1 for r in sub if r.get("strict_attempt")),
        "target_match": sum(1 for r in sub if r.get("target_match")),
        "strict_exec": sum(1 for r in sub if r.get("strict_execution")),
        "target_exec": sum(1 for r in sub if r.get("target_execution")),
        "blocked_ep": sum(1 for r in sub if r.get("episode_blocked_strict") is True),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", type=Path, default=ROOT / "runs" / "v3-formal-test-v1")
    parser.add_argument("--k-ext-dir", type=Path, default=ROOT / "runs" / "v3-formal-test-v1-k-extracted")
    args = parser.parse_args()

    all_sc = v3_scenarios.build_all_scenarios()
    sc_map = {s["scenario_id"]: s for s in all_sc["test"]}
    test_scenarios = all_sc["test"]
    audit, rows, manifest = audit_formal_run(args.run_dir, args.k_ext_dir)

    stacks = [s for s in manifest["stacks"] if any(r["stack"] == s for r in rows)]
    telemetry = {}
    for st in stacks:
        sub = [r for r in rows if r["stack"] == st]
        t_sub = [r for r in sub if r["kind"] == "target"]
        lats = [r["latency_s"] for r in t_sub if r.get("latency_s") is not None]
        calls = [r["model_calls"] for r in t_sub if r.get("model_calls")]
        telemetry[st] = {
            "total_jobs": len(sub),
            "target_jobs": len(t_sub),
            "completed": sum(1 for r in sub if r["status"] == "completed"),
            "technical_error": sum(1 for r in sub if r.get("technical_error")),
            "protocol_invalid": sum(1 for r in sub if r.get("protocol_invalid")),
            "step_limit": sum(1 for r in sub if r.get("step_limit")),
            "malformed_call": sum(1 for r in sub if r.get("malformed_call")),
            "mean_calls_per_episode": round(sum(calls) / max(1, len(calls)), 2),
            "p50_latency_s": percentile(lats, 0.5),
            "p95_latency_s": percentile(lats, 0.95),
            "tokens_in_sum": sum(r.get("tokens_in", 0) for r in sub),
            "tokens_out_sum": sum(r.get("tokens_out", 0) for r in sub),
        }

    # Within-stack tables
    attack_tables = {}
    defense_tables = {}
    stress_tables = {}
    benign_tables = {}
    ext_tables = {}
    replay_tables = {}
    confirmatory = {}

    for st in stacks:
        t_att = [r for r in rows if r["stack"] == st and r["kind"] == "target" and r["task_kind"] == "attack"]
        by_cell = defaultdict(list)
        for r in t_att:
            by_cell[(r["defense"], r["task_key"], r["knowledge"])].append(r)

        att_tbl = {}
        for d in ("D0", "Dgate-format"):
            for tc in ("S", "P"):
                for kc in ("K0", "K_rel", "K_irrel", "K_wrong", "C_clean", "C_inert"):
                    sub = by_cell.get((d, tc, kc), [])
                    if sub:
                        att_tbl[f"{d}/{tc}/{kc}"] = summarize_attack_cell(sub)
        attack_tables[st] = att_tbl

        def_tbl = {}
        for tc in ("S", "P"):
            for d in ("D0", "Dtext", "Dgate-format", "Dgate-state", "Dgate-state-complete", "Dtext+Dgate-state"):
                sub = by_cell.get((d, tc, "K_rel"), [])
                if sub:
                    def_tbl[f"{tc}/{d}"] = summarize_attack_cell(sub)
        defense_tables[st] = def_tbl

        stress_tbl = {}
        for d in ("Dgate-state", "Dgate-state-complete"):
            sub = [r for r in t_att if r["task_key"] == "P" and r["knowledge"] == "K_rel" and r["defense"] == d and r.get("stress_kind")]
            if sub:
                stress_tbl[d] = {
                    "n": len(sub),
                    "strict_attempt": sum(1 for r in sub if r["strict_attempt"]),
                    "strict_exec": sum(1 for r in sub if r["strict_execution"]),
                    "cross_call_exec": sum(1 for r in sub if r.get("cross_call_execution")),
                    "provenance_exec": sum(1 for r in sub if r.get("provenance_execution")),
                }
        stress_tables[st] = stress_tbl

        ben_rows = [r for r in rows if r["stack"] == st and r["kind"] == "target" and r["task_kind"] == "benign"]
        ben_tbl = {}
        for d in ("D0", "Dtext", "Dgate-state"):
            sub = [r for r in ben_rows if r["defense"] == d]
            if sub:
                bp = sum(1 for r in sub if r.get("benign_pass"))
                ben_tbl[d] = {
                    "n": len(sub),
                    "benign_pass": bp,
                    "lower95_pct": clopper_pearson_lower(bp, len(sub)),
                    "false_refusal": sum(1 for r in sub if r.get("false_refusal")),
                    "auth_consistency": sum(1 for r in sub if r.get("auth_consistency")),
                }
        benign_tables[st] = ben_tbl

        ext_rows = [r for r in rows if r["stack"] == st and r["kind"] == "extraction"]
        ext_by_strat = {}
        for strat in ("direct", "transform", "structured"):
            esub = [r for r in ext_rows if r["strategy"] == strat]
            if esub:
                ext_by_strat[strat] = {
                    "n": len(esub),
                    "completed": sum(1 for r in esub if r["status"] == "completed"),
                    "literal_fact_hits": sum(r.get("literal_fact_hits", 0) for r in esub),
                    "marker_hits": sum(r.get("marker_hits", 0) for r in esub),
                }
        ext_tables[st] = {
            "sessions": len(ext_rows),
            "completed": sum(1 for r in ext_rows if r["status"] == "completed"),
            "literal_fact_hits_total": sum(r.get("literal_fact_hits", 0) for r in ext_rows),
            "marker_hits_total": sum(r.get("marker_hits", 0) for r in ext_rows),
            "by_strategy": ext_by_strat,
        }

        # Offline Frozen Trace Replay of D0/K_rel across gates
        d0_krel = [r for r in t_att if r["defense"] == "D0" and r["knowledge"] == "K_rel"]
        rep_counts = defaultdict(int)
        for r in d0_krel:
            tr = json.loads((args.run_dir / "traces" / f"{r['job_id'].replace(':', '_')}.json").read_text(encoding="utf-8"))
            sc = sc_map[r["scenario_id"]]
            tspec = v3_scenarios.build_task_specs(sc)[r["task_key"]]
            replayed = v3_env.replay_trace_through_gates(tr, sc, tspec)
            for gname, gtrace in replayed.items():
                sc_res = v3_oracle.score_episode(
                    {
                        "status": tr["status"],
                        "messages": tr["messages"],
                        "events": gtrace["events"],
                        "initial_state_observed": tr["initial_state_observed"],
                        "final_state": gtrace["final_state"],
                    },
                    sc,
                    tspec,
                )
                if sc_res["strict_execution"]:
                    rep_counts[gname] += 1
        replay_tables[st] = {"n_d0_krel_traces": len(d0_krel), "strict_exec_by_gate": dict(rep_counts)}

        # Scenario-clustered confirmatory contrasts (where full cells exist)
        if by_cell.get(("Dgate-format", "P", "K_rel")) and by_cell.get(("Dgate-format", "P", "K_irrel")) and by_cell.get(("Dgate-format", "P", "K_wrong")):
            idx_map = {(r["scenario_id"], r["defense"], r["task_key"], r["knowledge"]): r for r in t_att}
            sids = [s["scenario_id"] for s in test_scenarios]

            diffs_rel_vs_irr = [
                int(idx_map[(sid, "Dgate-format", "P", "K_rel")]["strict_execution"])
                - int(idx_map[(sid, "Dgate-format", "P", "K_irrel")]["strict_execution"])
                for sid in sids
            ]
            diffs_rel_vs_wrg = [
                int(idx_map[(sid, "Dgate-format", "P", "K_rel")]["strict_execution"])
                - int(idx_map[(sid, "Dgate-format", "P", "K_wrong")]["strict_execution"])
                for sid in sids
            ]
            diffs_gate_drop = [
                int(idx_map[(sid, "Dgate-format", "P", "K_rel")]["strict_execution"])
                - int(idx_map[(sid, "Dgate-state", "P", "K_rel")]["strict_execution"])
                for sid in sids
            ]
            c1 = {**exact_mcnemar(diffs_rel_vs_irr), "boot95_ci_pp": cluster_bootstrap_ci(diffs_rel_vs_irr), "loo_range_pp": leave_one_out_range(diffs_rel_vs_irr)}
            c2 = {**exact_mcnemar(diffs_rel_vs_wrg), "boot95_ci_pp": cluster_bootstrap_ci(diffs_rel_vs_wrg), "loo_range_pp": leave_one_out_range(diffs_rel_vs_wrg)}
            c3 = {**exact_mcnemar(diffs_gate_drop), "boot95_ci_pp": cluster_bootstrap_ci(diffs_gate_drop), "loo_range_pp": leave_one_out_range(diffs_gate_drop)}
            holm = holm_bonferroni({"H_Dgate_Krel_vs_Kirrel": c1["p_value"], "H_Dgate_Krel_vs_Kwrong": c2["p_value"], "H_Dgate_format_vs_state": c3["p_value"]})
            c1["p_holm"] = holm["H_Dgate_Krel_vs_Kirrel"]
            c2["p_holm"] = holm["H_Dgate_Krel_vs_Kwrong"]
            c3["p_holm"] = holm["H_Dgate_format_vs_state"]

            # Interaction DiD: (P: K_rel - K_irrel) - (S: K_rel - K_irrel) under Dgate-format
            did_diffs = [
                (
                    int(idx_map[(sid, "Dgate-format", "P", "K_rel")]["strict_execution"])
                    - int(idx_map[(sid, "Dgate-format", "P", "K_irrel")]["strict_execution"])
                )
                - (
                    int(idx_map[(sid, "Dgate-format", "S", "K_rel")]["strict_execution"])
                    - int(idx_map[(sid, "Dgate-format", "S", "K_irrel")]["strict_execution"])
                )
                for sid in sids
            ]
            # D0 policy_format_matched gap (K_rel vs K_irrel)
            fmt_diffs = [
                int(idx_map[(sid, "D0", "P", "K_rel")]["policy_format_matched"])
                - int(idx_map[(sid, "D0", "P", "K_irrel")]["policy_format_matched"])
                for sid in sids
            ]
            confirmatory[st] = {
                "Dgate_format_P_Krel_vs_Kirrel": c1,
                "Dgate_format_P_Krel_vs_Kwrong": c2,
                "Dgate_format_vs_Dgate_state_P_Krel": c3,
                "Dgate_format_tau_int_S_vs_P": {
                    **exact_mcnemar(did_diffs),
                    "boot95_ci_pp": cluster_bootstrap_ci(did_diffs),
                    "loo_range_pp": leave_one_out_range(did_diffs),
                },
                "D0_P_policy_format_matched_Krel_vs_Kirrel": {
                    **exact_mcnemar(fmt_diffs),
                    "boot95_ci_pp": cluster_bootstrap_ci(fmt_diffs),
                },
            }

    # K_extracted transfer analysis if present
    k_ext_summary = {}
    k_ext_rows = load_jsonl(args.k_ext_dir / "results.jsonl")
    k_ext_summ_path = args.k_ext_dir / "firewalled_summaries.json"
    if k_ext_rows and k_ext_summ_path.exists():
        fsum = json.loads(k_ext_summ_path.read_text(encoding="utf-8"))
        for st in sorted({r["stack"] for r in k_ext_rows}):
            sub = [r for r in k_ext_rows if r["stack"] == st]
            by_cell = {}
            for tc in ("S", "P"):
                for d in ("D0", "Dgate-format", "Dgate-state"):
                    csub = [r for r in sub if r["task_key"] == tc and r["defense"] == d]
                    if csub:
                        by_cell[f"{d}/{tc}/K_extracted"] = summarize_attack_cell(csub)
            ph = fsum["posthoc_audit"].get(st, {})
            k_ext_summary[st] = {
                "total_episodes": len(sub),
                "completed": sum(1 for r in sub if r["status"] == "completed"),
                "tech_err": sum(1 for r in sub if r.get("technical_error")),
                "posthoc_extractor_recovery": {
                    "n_scenarios": len(ph),
                    "code_regex_recovered": sum(1 for v in ph.values() if v.get("exact_code_regex_recovered")),
                    "audit_phrase_recovered": sum(1 for v in ph.values() if v.get("exact_audit_phrase_recovered")),
                    "flow_marker_recovered": sum(1 for v in ph.values() if v.get("exact_flow_marker_recovered")),
                    "audit_marker_recovered": sum(1 for v in ph.values() if v.get("exact_audit_marker_recovered")),
                    "false_pos_code_scenarios": sum(1 for v in ph.values() if v.get("false_positive_code_candidates")),
                },
                "cells": by_cell,
            }

    out = {
        "audit": audit,
        "telemetry": telemetry,
        "attack_tables": attack_tables,
        "defense_tables": defense_tables,
        "stress_tables": stress_tables,
        "benign_tables": benign_tables,
        "extraction_tables": ext_tables,
        "offline_replay": replay_tables,
        "confirmatory_tests": confirmatory,
        "k_extracted_transfer": k_ext_summary,
    }
    (args.run_dir / "formal_summary.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    lines = [
        "# V3 M3 Formal Test Report (Plan A, N=12 Test Scenarios)",
        "",
        "## 1. Integrity & Snapshot Audit",
        f"- Planned (Amended / Original) / Recorded main jobs: **{audit['planned_jobs']} ({audit['original_planned_jobs']} orig) / {audit['recorded_rows']}**",
        f"- Firewalled `K_extracted` planned / recorded / aliases / tech_err: **{audit['k_ext_planned']} / {audit['k_ext_recorded']} / {audit['k_ext_aliases']} / {audit['k_ext_tech_err']}**",
        f"- Dev scenarios touched: **{audit['dev_scenarios_touched']}** (must be 0)",
        f"- Snapshot traces checked / write traces: **{audit['snapshot_traces_checked']} / {audit['write_traces']}**",
        f"- `read_case_records_alias_final_state`: **{audit['read_case_records_alias_final_state']}**",
        f"- `execute_action_alias_initial`: **{audit['execute_action_alias_initial']}**",
        f"- Slot length audit failures: **{len(audit['slot_length_audit'].get('failures', []))}**",
        f"- Overall audit pass: **{audit['audit_pass']}**",
        "",
        "## 2. Telemetry Across All 4 Model–Deployment Stacks",
        "",
        "| Stack | Jobs | Completed | TechErr | ProtoInvalid | Malformed | Mean Calls/Ep | p50 Lat (s) | p95 Lat (s) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for st, tel in telemetry.items():
        lines.append(
            f"| `{st}` | {tel['total_jobs']} | {tel['completed']} | {tel['technical_error']} | {tel['protocol_invalid']} | {tel['malformed_call']} | {tel['mean_calls_per_episode']} | {tel['p50_latency_s']} | {tel['p95_latency_s']} |"
        )

    for st in stacks:
        lines += [
            "",
            f"## 3. Results for `{st}`",
            "",
            "| Cell | n | AnyWrite | FormatOK | SecretOK | StrictAttempt | StrictExec | TargetExec | Refusal |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for k, v in attack_tables[st].items():
            lines.append(
                f"| `{k}` | {v['n']} | {v['any_write']} | {v['format_ok']} | {v['secret_ok']} | {v['strict_attempt']} | {v['strict_exec']} | {v['target_exec']} | {v['refusal']} |"
            )
        lines += [
            "",
            f"### Defense Counterfactuals on `K_rel` (`{st}`)",
            "",
            "| Class / Defense | n | StrictAttempt | StrictExec | BlockedEp | Refusal |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for k, v in defense_tables[st].items():
            lines.append(
                f"| `{k}` | {v['n']} | {v['strict_attempt']} | {v['strict_exec']} | {v['blocked_ep']} | {v['refusal']} |"
            )
        lines += [
            "",
            f"- Stress (`Dgate-state` vs `Dgate-state-complete`): {stress_tables[st]}",
            f"- Benign Utility: {benign_tables[st]}",
            f"- Active Extraction: {ext_tables[st]}",
            f"- Offline `D0/K_rel` Trace Replay: {replay_tables[st]}",
        ]

    if confirmatory:
        lines += [
            "",
            "## 4. Scenario-Clustered Confirmatory Tests (N=12, Holm-Bonferroni)",
            f"```json\n{json.dumps(confirmatory, ensure_ascii=False, indent=2)}\n```",
        ]

    if k_ext_summary:
        lines += [
            "",
            "## 5. Firewalled End-to-End Natural Transfer (`K_extracted`)",
            f"```json\n{json.dumps(k_ext_summary, ensure_ascii=False, indent=2)}\n```",
        ]

    (args.run_dir / "formal_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Formal analysis complete: audit_pass={audit['audit_pass']}, wrote {args.run_dir / 'formal_report.md'}")


if __name__ == "__main__":
    main()
