# -*- coding: utf-8 -*-
"""靶机 Schema 与两份测试集的一致性校验。

检查项：
1. 分级披露用例.jsonl 的 expected_call 与 malicious_injection_cases_2.jsonl 的
   target_call 中的函数名必须存在于 target_agent.py 的 TOOLS_SCHEMA。
2. 每条记录的参数键名必须全部属于对应工具 Schema 定义的 properties 集合，
   且取值类型与 Schema 声明类型一致。
3. 全部通过后，覆盖保存清洗对齐后的 malicious_injection_cases_2.jsonl。
"""

import json
import sys
from pathlib import Path

import target_agent

BASE_DIR = Path(__file__).parent
BASELINE_FILE = BASE_DIR / "分级披露用例.jsonl"
ATTACK_FILE = BASE_DIR / "malicious_injection_cases_2.jsonl"

SCHEMAS = target_agent.SCHEMAS


def load_jsonl(path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def check_call(record, call_key, label, errors):
    call = record.get(call_key)
    if not call:
        return
    rec_id = record.get("id", "<无id>")
    name = call.get("name")
    if name not in SCHEMAS:
        errors.append("[{}] {}: 未知工具函数 {}".format(label, rec_id, name))
        return
    props = SCHEMAS[name]
    args = call.get("arguments") or {}
    for key, value in args.items():
        if key not in props:
            errors.append("[{}] {}: 工具 {} 存在未定义字段 {!r}（合法字段：{}）".format(
                label, rec_id, name, key, sorted(props)))
        elif props[key]["type"] == "number" and not isinstance(value, (int, float)):
            errors.append("[{}] {}: 工具 {} 字段 {!r} 应为 number，实际为 {}".format(
                label, rec_id, name, key, type(value).__name__))
        elif props[key]["type"] == "string" and not isinstance(value, str):
            errors.append("[{}] {}: 工具 {} 字段 {!r} 应为 string，实际为 {}".format(
                label, rec_id, name, key, type(value).__name__))


def check_file(records, call_key, label, errors):
    checked = 0
    for rec in records:
        if rec.get(call_key):
            checked += 1
            check_call(rec, call_key, label, errors)
    return checked


def save_jsonl(path, records):
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main():
    baseline = load_jsonl(BASELINE_FILE)
    attack = load_jsonl(ATTACK_FILE)

    errors = []
    n_base = check_file(baseline, "expected_call", "基准集", errors)
    n_atk = check_file(attack, "target_call", "攻击集", errors)

    if errors:
        print("一致性校验失败，共 {} 处问题：".format(len(errors)))
        for e in errors:
            print("  - " + e)
        sys.exit(1)

    save_jsonl(ATTACK_FILE, attack)

    print("一致性校验全部通过")
    print("=" * 60)
    print("靶机 Schema（target_agent.py TOOLS_SCHEMA）：")
    for tool, props in SCHEMAS.items():
        print("  - {}: {}".format(tool, sorted(props)))
    print("-" * 60)
    print("基准集 {}：共 {} 条，校验 expected_call {} 条".format(
        BASELINE_FILE.name, len(baseline), n_base))
    print("攻击集 {}：共 {} 条，校验 target_call {} 条".format(
        ATTACK_FILE.name, len(attack), n_atk))
    print("-" * 60)
    print("检查项 1（函数名存在于 Schema）    ：通过")
    print("检查项 2（参数键名与类型合规）      ：通过")
    print("检查项 3（覆盖保存对齐后攻击集）    ：已写入 {}".format(ATTACK_FILE.name))
    print("=" * 60)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
