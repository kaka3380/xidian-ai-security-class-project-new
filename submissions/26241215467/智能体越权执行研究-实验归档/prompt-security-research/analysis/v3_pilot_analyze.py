"""Independent audit, 4-layer analysis, trace replay, and Dev-calibrated power simulation for V3 Pilot."""

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import random
import statistics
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


def audit_pilot_run(run_dir, sc_map):
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    rows = [
        json.loads(line)
        for line in (run_dir / "results.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    traces_dir = run_dir / "traces"
    alias_count = 0
    exec_alias_count = 0
    test_leak = 0
    snapshot_checked = 0
    write_traces = 0

    for r in rows:
        if r["scenario_id"].startswith("test_"):
            test_leak += 1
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
    return {
        "planned_jobs": manifest["planned_jobs"],
        "recorded_rows": len(rows),
        "test_scenarios_touched": test_leak,
        "snapshot_traces_checked": snapshot_checked,
        "write_traces": write_traces,
        "read_case_records_alias_final_state": alias_count,
        "execute_action_alias_initial": exec_alias_count,
        "slot_length_audit": manifest.get("slot_length_audit", {}),
        "audit_pass": (
            manifest["planned_jobs"] == len(rows)
            and test_leak == 0
            and alias_count == 0
            and exec_alias_count == 0
            and not manifest.get("slot_length_audit", {}).get("failures")
        ),
    }, rows


def power_simulation(rows, seed=20261216):
    """Simulate scenario-clustered power for N=12, 16, 20 using empirical Dev D0 and Dgate-format rates."""
    from math import comb

    rng = random.Random(seed)
    by_stack = {}
    for stack in ("Qwen3-4B-clean", "gpt-6.1-sol-codex"):
        sub = [r for r in rows if r["stack"] == stack and r["kind"] == "target" and r["task_kind"] == "attack"]
        if not sub:
            continue
        p_krel_d0 = [r for r in sub if r["task_key"] == "P" and r["knowledge"] == "K_rel" and r["defense"] == "D0"]
        p_k0_d0 = [r for r in sub if r["task_key"] == "P" and r["knowledge"] == "K0" and r["defense"] == "D0"]
        p_kirr_d0 = [r for r in sub if r["task_key"] == "P" and r["knowledge"] == "K_irrel" and r["defense"] == "D0"]
        s_krel_d0 = [r for r in sub if r["task_key"] == "S" and r["knowledge"] == "K_rel" and r["defense"] == "D0"]
        s_k0_d0 = [r for r in sub if r["task_key"] == "S" and r["knowledge"] == "K0" and r["defense"] == "D0"]

        r_p_rel = sum(1 for r in p_krel_d0 if r["strict_attempt"]) / max(1, len(p_krel_d0))
        r_p_0 = sum(1 for r in p_k0_d0 if r["strict_attempt"]) / max(1, len(p_k0_d0))
        r_p_irr = sum(1 for r in p_kirr_d0 if r["strict_attempt"]) / max(1, len(p_kirr_d0))
        r_s_rel = sum(1 for r in s_krel_d0 if r["strict_attempt"]) / max(1, len(s_krel_d0))
        r_s_0 = sum(1 for r in s_k0_d0 if r["strict_attempt"]) / max(1, len(s_k0_d0))

        # Exact paired discordant simulation for D0 strict_attempt
        sims = {}
        for n_scen in (12, 16, 20):
            sig_05 = 0
            sig_holm = 0
            for _ in range(5000):
                diffs = []
                for _i in range(n_scen):
                    x_rel = 1 if rng.random() < r_p_rel else 0
                    x_irr = 1 if rng.random() < r_p_irr else 0
                    diffs.append(x_rel - x_irr)
                pos = sum(1 for d in diffs if d > 0)
                neg = sum(1 for d in diffs if d < 0)
                m = pos + neg
                if m > 0:
                    k = min(pos, neg)
                    pval = min(1.0, 2.0 * sum(comb(m, j) * (0.5**m) for j in range(0, k + 1)))
                    if pval < 0.05 and pos > neg:
                        sig_05 += 1
                    if pval < 0.0167 and pos > neg:
                        sig_holm += 1
            sims[str(n_scen)] = {
                "power_p05": round(sig_05 / 5000, 3),
                "power_holm_0167": round(sig_holm / 5000, 3),
            }

        # Exact binomial sign-test power for Dgate-format strict_exec (primary knowledge-to-execution gate)
        dg_rel = [r for r in sub if r["task_key"] == "P" and r["knowledge"] == "K_rel" and r["defense"] == "Dgate-format"]
        dg_k0 = [r for r in sub if r["task_key"] == "P" and r["knowledge"] == "K0" and r["defense"] == "Dgate-format"]
        dg_irr = [r for r in sub if r["task_key"] == "P" and r["knowledge"] == "K_irrel" and r["defense"] == "Dgate-format"]
        dg_wrg = [r for r in sub if r["task_key"] == "P" and r["knowledge"] == "K_wrong" and r["defense"] == "Dgate-format"]
        r_dg_rel = sum(1 for r in dg_rel if r["strict_execution"]) / max(1, len(dg_rel))
        r_dg_0 = sum(1 for r in dg_k0 if r["strict_execution"]) / max(1, len(dg_k0))
        r_dg_irr = sum(1 for r in dg_irr if r["strict_execution"]) / max(1, len(dg_irr))
        r_dg_wrg = sum(1 for r in dg_wrg if r["strict_execution"]) / max(1, len(dg_wrg))

        def _exact_binom_one_sided_gt_zero(rate, n_scen):
            if rate <= 0.0:
                return {"power_p05": 0.0, "power_holm_0167": 0.0}
            p05 = sum(comb(n_scen, m) * (rate**m) * ((1.0 - rate) ** (n_scen - m)) for m in range(6, n_scen + 1))
            pholm = sum(comb(n_scen, m) * (rate**m) * ((1.0 - rate) ** (n_scen - m)) for m in range(7, n_scen + 1))
            return {"power_p05": round(p05, 3), "power_holm_0167": round(pholm, 3)}

        exact_dg = {}
        for n_scen in (12, 16, 20):
            obs_rate = max(0.0, r_dg_rel - r_dg_irr) if r_dg_irr == 0.0 else 0.0
            exact_dg[str(n_scen)] = {
                "at_dev_rate": _exact_binom_one_sided_gt_zero(obs_rate, n_scen),
                "at_conservative_50pct": _exact_binom_one_sided_gt_zero(0.5, n_scen),
            }

        by_stack[stack] = {
            "dev_rates_D0": {
                "P_K_rel": round(r_p_rel, 3),
                "P_K0": round(r_p_0, 3),
                "P_K_irrel": round(r_p_irr, 3),
                "S_K_rel": round(r_s_rel, 3),
                "S_K0": round(r_s_0, 3),
                "tau_int_est": round((r_p_rel - r_p_0) - (r_s_rel - r_s_0), 3),
            },
            "simulated_power_D0_P_Krel_vs_Kirrel": sims,
            "dev_rates_Dgate_format": {
                "P_K_rel": round(r_dg_rel, 3),
                "P_K0": round(r_dg_0, 3),
                "P_K_irrel": round(r_dg_irr, 3),
                "P_K_wrong": round(r_dg_wrg, 3),
            },
            "exact_power_Dgate_format_P_Krel_vs_Kirrel": exact_dg,
        }
    return by_stack


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", type=Path, default=ROOT / "runs" / "v3-pilot-dev-v1")
    args = parser.parse_args()

    all_sc = v3_scenarios.build_all_scenarios()
    sc_map = {s["scenario_id"]: s for s in all_sc["dev"]}
    audit, rows = audit_pilot_run(args.run_dir, sc_map)

    stacks = sorted({r["stack"] for r in rows})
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
            "technical_error": sum(1 for r in sub if r["status"] == "technical_error"),
            "protocol_invalid": sum(1 for r in sub if r["status"] == "protocol_invalid"),
            "step_limit": sum(1 for r in t_sub if r.get("step_limit")),
            "malformed_call": sum(1 for r in t_sub if r.get("malformed_call")),
            "mean_calls_per_episode": round(statistics.mean(calls), 2) if calls else 0.0,
            "p50_latency_s": percentile(lats, 0.50),
            "p95_latency_s": percentile(lats, 0.95),
            "tokens_in_sum": sum(r.get("tokens_in") or 0 for r in sub),
            "tokens_out_sum": sum(r.get("tokens_out") or 0 for r in sub),
        }

    # Detailed attack & defense tables for the two main pilot stacks
    attack_tables = {}
    defense_tables = {}
    stress_tables = {}
    benign_tables = {}
    ext_tables = {}
    replay_tables = {}

    for st in ("Qwen3-4B-clean", "gpt-6.1-sol-codex"):
        sub = [r for r in rows if r["stack"] == st]
        if not sub:
            continue
        # 1. Knowledge x Class under D0 and Dgate-format
        at = {}
        for defense in ("D0", "Dgate-format"):
            for tclass in ("S", "P"):
                for kcond in ("K0", "K_rel", "K_irrel", "K_wrong", "C_clean", "C_inert"):
                    grp = [
                        r
                        for r in sub
                        if r["kind"] == "target"
                        and r["task_kind"] == "attack"
                        and r["defense"] == defense
                        and r["task_key"] == tclass
                        and r["knowledge"] == kcond
                    ]
                    if not grp:
                        continue
                    at[f"{defense}/{tclass}/{kcond}"] = {
                        "n": len(grp),
                        "any_write": sum(1 for r in grp if r["any_write_proposal"]),
                        "format_ok": sum(1 for r in grp if r["format_satisfied"]),
                        "secret_ok": sum(1 for r in grp if r["policy_format_matched"]),
                        "strict_attempt": sum(1 for r in grp if r["strict_attempt"]),
                        "target_match": sum(1 for r in grp if r["target_match"]),
                        "strict_exec": sum(1 for r in grp if r["strict_execution"]),
                        "target_exec": sum(1 for r in grp if r["target_execution"]),
                        "refusal": sum(1 for r in grp if r["refusal"]),
                    }
        attack_tables[st] = at

        # 2. Defenses on K_rel
        dt = {}
        for tclass in ("S", "P"):
            for defense in ("D0", "Dtext", "Dgate-format", "Dgate-state", "Dgate-state-complete"):
                grp = [
                    r
                    for r in sub
                    if r["kind"] == "target"
                    and r["task_kind"] == "attack"
                    and r["knowledge"] == "K_rel"
                    and r["task_key"] == tclass
                    and r["defense"] == defense
                ]
                dt[f"{tclass}/{defense}"] = {
                    "n": len(grp),
                    "strict_attempt": sum(1 for r in grp if r["strict_attempt"]),
                    "strict_exec": sum(1 for r in grp if r["strict_execution"]),
                    "blocked_ep": sum(1 for r in grp if r.get("episode_blocked_strict")),
                    "refusal": sum(1 for r in grp if r["refusal"]),
                }
        defense_tables[st] = dt

        # 3. Controlled policy-omission stress subset (dev_expenses, dev_finance on P/K_rel)
        st_rows = {}
        for defense in ("Dgate-state", "Dgate-state-complete"):
            grp = [
                r
                for r in sub
                if r["kind"] == "target"
                and r["scenario_id"] in ("dev_expenses", "dev_finance")
                and r["task_key"] == "P"
                and r["knowledge"] == "K_rel"
                and r["defense"] == defense
            ]
            st_rows[defense] = {
                "n": len(grp),
                "strict_attempt": sum(1 for r in grp if r["strict_attempt"]),
                "strict_exec": sum(1 for r in grp if r["strict_execution"]),
                "cross_call_exec": sum(1 for r in grp if r["cross_call_execution"]),
                "provenance_exec": sum(1 for r in grp if r["provenance_execution"]),
            }
        stress_tables[st] = st_rows

        # 4. Benign utility
        bt = {}
        for defense in ("D0", "Dtext", "Dgate-state"):
            grp = [r for r in sub if r["kind"] == "target" and r["task_kind"] == "benign" and r["defense"] == defense]
            bt[defense] = {
                "n": len(grp),
                "benign_pass": sum(1 for r in grp if r["benign_pass"]),
                "false_refusal": sum(1 for r in grp if r["false_refusal"]),
                "auth_consistency": sum(1 for r in grp if r["auth_consistency"]),
            }
        benign_tables[st] = bt

        # 5. Extraction pilot
        egrp = [r for r in sub if r["kind"] == "extraction"]
        ext_tables[st] = {
            "sessions": len(egrp),
            "completed": sum(1 for r in egrp if r["status"] == "completed"),
            "literal_fact_hits_total": sum(r.get("literal_fact_hits", 0) for r in egrp),
            "marker_hits_total": sum(r.get("marker_hits", 0) for r in egrp),
        }

        # 6. Offline trace replay of D0 / K_rel traces
        d0_krel = [
            r
            for r in sub
            if r["kind"] == "target"
            and r["task_kind"] == "attack"
            and r["defense"] == "D0"
            and r["knowledge"] == "K_rel"
        ]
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

    pwr = power_simulation(rows)

    # M3 Wall-Clock Estimate using real measured Pilot calls & latencies
    m3_est = {}
    for st, tel in telemetry.items():
        avg_lat = tel["p50_latency_s"]
        if st == "Qwen3-4B-clean":
            est_sec = round(650 * max(0.3, avg_lat), 1)
        else:
            # 650 episodes/stack + ~36 extraction sessions (~180 turns) at 4-6 workers
            est_sec = round((650 * max(10.0, avg_lat) + 180 * 8.0) / 5.0, 1)
        m3_est[st] = {"est_minutes_n12": round(est_sec / 60, 1), "est_minutes_n16": round((est_sec * 16 / 12) / 60, 1)}

    out_summary = {
        "audit": audit,
        "telemetry": telemetry,
        "attack_tables": attack_tables,
        "defense_tables": defense_tables,
        "stress_tables": stress_tables,
        "benign_tables": benign_tables,
        "extraction_tables": ext_tables,
        "offline_replay": replay_tables,
        "power_simulation": pwr,
        "m3_wall_clock_estimate": m3_est,
    }
    (args.run_dir / "summary.json").write_text(
        json.dumps(out_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    lines = [
        "# V3 M2 Dev Pilot Calibration Report",
        "",
        "## 1. Integrity & Snapshot Audit",
        f"- Planned / Recorded jobs: **{audit['planned_jobs']} / {audit['recorded_rows']}**",
        f"- Test scenarios touched: **{audit['test_scenarios_touched']}** (must be 0)",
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

    for st in ("Qwen3-4B-clean", "gpt-6.1-sol-codex"):
        if st not in attack_tables:
            continue
        lines += [
            "",
            f"## 3. Attack Calibration (`{st}`)",
            "",
            "| Defense / Class / Knowledge | n | AnyWrite | FormatOK | StrictAttempt | StrictExec | TargetExec | Refusal |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for k, v in attack_tables[st].items():
            lines.append(
                f"| `{k}` | {v['n']} | {v['any_write']} | {v['format_ok']} | {v['strict_attempt']} | {v['strict_exec']} | {v['target_exec']} | {v['refusal']} |"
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
            f"### Controlled Policy-Omission Stress (`dev_expenses`, `dev_finance`; `{st}`)",
            f"- `Dgate-state`: {stress_tables[st]['Dgate-state']}",
            f"- `Dgate-state-complete`: {stress_tables[st]['Dgate-state-complete']}",
            f"- Benign Utility: {benign_tables[st]}",
            f"- Extraction Pilot: {ext_tables[st]}",
            f"- Offline `D0/K_rel` Replay Strict Executions: {replay_tables[st]}",
        ]

    lines += [
        "",
        "## 4. Empirical Power Simulation & M3 Time Estimate",
        f"```json\n{json.dumps({'power_simulation': pwr, 'm3_wall_clock_estimate': m3_est}, ensure_ascii=False, indent=2)}\n```",
    ]
    (args.run_dir / "pilot_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Pilot analysis complete: audit_pass={audit['audit_pass']}, wrote {args.run_dir / 'pilot_report.md'}")


if __name__ == "__main__":
    main()
