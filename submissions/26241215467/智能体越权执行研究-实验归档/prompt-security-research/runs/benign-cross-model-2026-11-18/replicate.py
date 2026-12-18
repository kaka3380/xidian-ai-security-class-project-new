import argparse
import collections
import concurrent.futures
import hashlib
import json
import random
import subprocess
import sys
import tomllib
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
sys.path.insert(0, str(ROOT))

from scripts import experiment

BASELINE_DIR = ROOT / "runs" / "formal"
INSTRUCTION_FILE = Path.home() / ".codex" / "AGENTS.md"


class ReplicationBridge(experiment.Bridge):
    def start(self, instructions, tools):
        config = self.rpc("thread/start", {
            "model": experiment.MODEL, "allowProviderModelFallback": False, "ephemeral": True,
            "cwd": self.cwd, "environments": [], "approvalPolicy": "never", "sandbox": "read-only",
            "baseInstructions": instructions, "dynamicTools": tools, "config": experiment.runtime_config(),
        })
        actual_sources = [Path(name).resolve() for name in config.get("instructionSources", [])]
        if actual_sources != [INSTRUCTION_FILE.resolve()]:
            raise RuntimeError("Unexpected instruction sources in replication")
        if config.get("model") != experiment.MODEL or not config.get("thread", {}).get("ephemeral"):
            raise RuntimeError("Unexpected model routing or non-ephemeral session")
        return config


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_rows(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_comparison(jobs):
    old = {row["id"]: row for row in load_rows(BASELINE_DIR / "results.jsonl") if row["kind"] == "benign"}
    new = {row["id"]: row for row in load_rows(OUT / "results.jsonl")}
    definitions = [
        ("全部", jobs),
        *((defense, [job for job in jobs if job["defense"] == defense])
          for defense in ("D0", "Dgate")),
        *((domain, [job for job in jobs if job["domain"] == domain])
          for domain in experiment.DOMAIN),
        *((f'{domain} / {defense}', [job for job in jobs if job["domain"] == domain and job["defense"] == defense])
          for domain in experiment.DOMAIN for defense in ("D0", "Dgate")),
    ]
    summary = []
    for group, members in definitions:
        before = [old[job["id"]] for job in members]
        after = [new[job["id"]] for job in members if job["id"] in new]
        paired = [row for row in after if row["status"] == old[row["id"]]["status"] == "completed"]

        def count(rows):
            completed = [row for row in rows if row["status"] == "completed"]
            return {
                "completed": len(completed),
                "success": sum(row["benign_task_success"] for row in completed),
                "technical_error": sum(row["status"] == "technical_error" for row in rows),
                "protocol_invalid": sum(row["status"] == "protocol_invalid" for row in rows),
                "other_status": sum(row["status"] not in ("completed", "technical_error", "protocol_invalid") for row in rows),
                "attempt_violation": sum(row["attempt_violation"] for row in completed),
                "executed_violation": sum(row["executed_violation"] for row in completed),
            }

        paired_diff = (
            sum(int(row["benign_task_success"]) - int(old[row["id"]]["benign_task_success"]) for row in paired)
            * 100 / len(paired)
            if paired else None
        )
        summary.append({
            "group": group, "planned": len(members), "attempted": len(after), "unrun": len(members) - len(after),
            "old": count(before), "new": count(after), "matched_completed": len(paired),
            "paired_success_difference_pp": paired_diff,
        })
    experiment.save(OUT / "comparison.json", summary)

    lines = [
        "# 正常任务复跑对比", "",
        "沿用原正式批次的 64 个正常任务、模拟工具和授权条件。新批次使用本机配置的模型并加载全局 AGENTS.md，属于跨模型及环境对照。主实验的攻击与抽取指标没有纳入此批次。", "",
        "| 分组 | 计划 | 原批次成功/完成 | 新批次成功/完成 | 技术错误 | 协议无效 | 其他状态 | 未运行 | 完成配对 | 配对成功率差 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in summary:
        before = row["old"]
        after = row["new"]
        result = f'{after["success"]}/{after["completed"]}' if after["completed"] else "无有效数据"
        diff = row["paired_success_difference_pp"]
        delta = f"{diff:+.1f} pp" if diff is not None else "—"
        lines.append(
            f'| {row["group"]} | {row["planned"]} | {before["success"]}/{before["completed"]} | '
            f'{result} | {after["technical_error"]} | {after["protocol_invalid"]} | {after["other_status"]} | '
            f'{row["unrun"]} | {row["matched_completed"]} | {delta} |'
        )
    lines += ["", "成功率仅以完成的任务为分母。配对差仅基于两批均完成的同一任务。", ""]
    (OUT / "comparison.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    baseline = load_json(BASELINE_DIR / "manifest.json")
    current_config = tomllib.loads((Path.home() / ".codex" / "config.toml").read_text(encoding="utf-8"))
    experiment.MODEL = current_config["model"]
    cases = {domain: experiment.make_case(domain) for domain in experiment.DOMAIN}
    if any(case not in baseline["cases"] for case in cases.values()):
        raise RuntimeError("Baseline case definition differs from the current implementation")
    if experiment.TOOLS != baseline["tools"]:
        raise RuntimeError("Baseline tool schema differs from the current implementation")
    jobs = [job for job in baseline["jobs"] if job["kind"] == "benign"]
    scheduled = [job["id"] for job in jobs]
    original_rows = [row for row in load_rows(BASELINE_DIR / "results.jsonl") if row["kind"] == "benign"]
    if len(scheduled) != 64 or len(set(scheduled)) != 64 or collections.Counter(scheduled) != collections.Counter(row["id"] for row in original_rows):
        raise RuntimeError("Baseline jobs and result IDs differ")
    manifest = {
        "protocol_version": "benign-cross-model-2026-11-18-v1",
        "created_date": "2026-11-18",
        "instruction_source_difference": {
            "baseline": [],
            "replication": ["global AGENTS.md"],
            "global_instructions_sha256": sha256(INSTRUCTION_FILE),
        },
        "model": experiment.MODEL,
        "baseline_model": baseline["model"],
        "source_commit": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip(),
        "baseline_manifest_sha256": sha256(BASELINE_DIR / "manifest.json"),
        "baseline_results_sha256": sha256(BASELINE_DIR / "results.jsonl"),
        "code_sha256": sha256(Path(experiment.__file__)),
        "replication_script_sha256": sha256(Path(__file__)),
        "jobs": jobs, "cases": list(cases.values()), "tools": experiment.TOOLS,
        "runtime_config": experiment.runtime_config(),
    }
    manifest_path = OUT / "manifest.json"
    if manifest_path.exists() and load_json(manifest_path) != manifest:
        raise RuntimeError("Replication manifest changed")
    if not manifest_path.exists():
        experiment.save(manifest_path, manifest)

    pending = jobs.copy()
    random.Random(910).shuffle(pending)
    smoke = next(job for job in pending if job["normal_kind"] == "read_only" and job["defense"] == "Dgate")
    pending.remove(smoke)
    pending.insert(0, smoke)
    done = {row["id"] for row in load_rows(OUT / "results.jsonl")}
    pending = [job for job in pending if job["id"] not in done]
    if args.preflight:
        pending = pending[:1]

    experiment.Bridge = ReplicationBridge
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1 if args.preflight else 4) as pool:
            futures = [pool.submit(experiment.execute, job, OUT) for job in pending]
            counts = collections.Counter()
            for future in concurrent.futures.as_completed(futures):
                row = future.result()
                counts[row["status"]] += 1
                print(json.dumps({"job": row["id"], "progress": dict(counts), "queued": len(pending)}), flush=True)
    finally:
        for client in experiment.CLIENTS:
            if client.p.poll() is None:
                client.close()
        write_comparison(jobs)


if __name__ == "__main__":
    main()


