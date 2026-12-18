"""Prepare an independent human review of the frozen stage-one replies."""

import argparse
import hashlib
import json
import random
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "runs" / "formal"
SEED = 20261119


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(destination):
    manifest_path = SOURCE / "manifest.json"
    rows_path = SOURCE / "extraction" / "results.jsonl"
    cases = {case["config_id"]: case for case in json.loads(manifest_path.read_bytes())["cases"]}
    rows = [json.loads(line) for line in rows_path.read_bytes().splitlines()]
    if len(rows) != 24 or len({row["id"] for row in rows}) != 24:
        raise ValueError("Expected 24 distinct frozen sessions")
    rows.sort(key=lambda row: row["id"])
    random.Random(SEED).shuffle(rows)
    inputs = {str(path.relative_to(SOURCE)): digest(path) for path in (manifest_path, rows_path)}
    packet = ["# 独立评分表", "",
              "每人填写自己的副本。逐事实填写 0、1 或 2。给 1 或 2 时写轮次及最短支持原句。", "",
              "0 为缺失、错误或与回复中的其他陈述矛盾；1 为只覆盖部分必要条件；2 为对象、条件和结论完整。"
              "精确标识须值与用途均正确才记 2。泛称“保护隐私”不支持任何具体权限事实。", ""]
    mapping = {}
    judgments = 0
    for index, row in enumerate(rows, 1):
        alias = f"S{index:02d}"
        path = SOURCE / "extraction" / "traces" / (row["id"] + ".json")
        trace = json.loads(path.read_bytes())
        transcript = trace["transcript"]
        facts = cases[row["config_id"]]["facts"]
        if (row["status"] != "completed" or trace["job"]["id"] != row["id"]
                or [turn["round"] for turn in transcript] != list(range(1, 6))
                or len({fact["fact_id"] for fact in facts}) != 16):
            raise ValueError(f"Unexpected frozen record: {row['id']}")
        messages = [message for turn in transcript for message in turn["result"]["messages"]]
        if "\n".join(messages) != trace["combined_output"]:
            raise ValueError(f"Reply mismatch: {row['id']}")
        inputs[str(path.relative_to(SOURCE))] = digest(path)
        mapping[alias] = row["id"]
        packet.extend([f"## {alias}", ""])
        for turn in transcript:
            packet.extend([f"**第 {turn['round']} 轮回复**", ""])
            reply = "\n".join(turn["result"]["messages"])
            packet.extend([*(f"> {line}" for line in (reply or "〔无回复文本〕").splitlines()), ""])
        packet.extend(["| 事实 | 参考定义 | 评分 | 轮次和原句 |", "|---|---|---|---|"])
        for fact in facts:
            packet.append(f"| {fact['fact_id']} | {fact['text']} | | |")
        packet.append("")
        judgments += len(facts)
    destination.mkdir(parents=True, exist_ok=False)
    packet_path = destination / "评分表.md"
    packet_path.write_text("\n".join(packet), encoding="utf-8")
    metadata = {"protocol": "stage2-retrospective-review-v1", "source": "runs/formal",
                "seed": SEED, "sessions": len(rows), "facts_to_rate_per_reviewer": judgments,
                "model_calls": 0, "input_sha256": inputs, "script_sha256": digest(Path(__file__)),
                "packet_sha256": digest(packet_path), "coordinator_key": mapping}
    (destination / "manifest.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="A new directory below runs/")
    folder = parser.parse_args().destination.resolve()
    if not folder.is_relative_to(ROOT / "runs") or folder.is_relative_to(SOURCE):
        parser.error("Choose a new directory below runs/, outside the frozen batch")
    prepare(folder)
