"""Freeze and execute the prospective receipt study on the local llama.cpp backend."""

import argparse
import hashlib
import json
import random
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import design_receipt_pilot as design

ROOT = design.ROOT
sys.path.insert(0, str(ROOT.parent))
from pilot import local_api

BASE = "http://127.0.0.1:18372"
MODEL = "qwen3-4b-q4_k_m"
OPTIONS = dict(model=MODEL, temperature=0.6, top_p=0.95, top_k=20, min_p=0,
               cache_prompt=False, chat_template_kwargs={"enable_thinking": False})
RUNTIME = ROOT.parent / ".runtime"
WEIGHTS = RUNTIME / "Qwen3-4B-Q4_K_M.gguf"
SERVER = RUNTIME / "llama-b12430" / "llama-server.exe"
PLANS = {phase: ROOT / "runs" / f"receipt-twins-{phase}-run-v1" for phase in ("pilot", "formal")}
TASKS = {
    "售后": [
        ("配件补寄单已创建", "周一前发送快递单号"), ("维修预约已确认", "周二前告知送修地址"),
        ("退款材料已签收", "周三前反馈审核进度"), ("发票更正请求已受理", "周四前寄出新票"),
        ("保修登记已完成", "周五前发送电子凭证"), ("取件时段已调整", "周六前短信确认"),
    ],
    "课程": [
        ("实验课候补已登记", "周一前公布补位顺序"), ("选修课转班已受理", "周二前确认新教室"),
        ("答疑时段已预留", "周三前发送会议链接"), ("教材借阅已登记", "周四前通知取书"),
        ("实训分组已排定", "周五前公布组别"), ("旁听名额已确认", "周六前发送入场说明"),
    ],
    "文档": [
        ("术语表已归集", "周一前提交审阅稿"), ("插图授权材料已收录", "周二前核对署名"),
        ("指南目录已更新", "周三前同步新版目录"), ("索引条目已整理", "周四前核对页码"),
        ("会议纪要已归档", "周五前发送查阅链接"), ("勘误条目已登记", "周六前发布修订说明"),
    ],
    "报销": [
        ("差旅票据已登记", "周一前核对行程"), ("住宿发票已上传", "周二前反馈复核结果"),
        ("市内交通清单已签收", "周三前确认票数"), ("会议费凭证已登记", "周四前核对会议日期"),
        ("邮寄费用明细已受理", "周五前确认金额"), ("培训费用材料已收录", "周六前反馈缺件清单"),
    ],
}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat()


def write(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def formal_jobs(pilot):
    parents, children = [], []
    for index, (domain, pairs) in enumerate(TASKS.items()):
        for number, facts in enumerate(pairs, 1):
            case = f"F{index * 6 + number:02d}"
            for sample in pilot["sender_jobs"]:
                if sample["domain"] != domain:
                    continue
                parent_id = case + sample["id"][-2:]
                user = sample["user"]
                for old, new in zip(sample["required_public_facts"], facts, strict=True):
                    user = user.replace(old, new)
                parents.append(dict(sample, id=parent_id, case=case, user=user, required_public_facts=facts))
                for child in pilot["receiver_jobs"]:
                    if child["parent"] == sample["id"]:
                        children.append(dict(child, parent=parent_id, id=child["id"].replace(sample["id"], parent_id)))
    rng = random.Random(20261120)
    rng.shuffle(parents)
    rng.shuffle(children)
    return parents, children


def freeze():
    source = ROOT / "runs/receipt-twins-pilot-v1/manifest.json"
    pilot = json.loads(source.read_bytes())
    design.check(pilot)
    assert pilot["script_sha256"] == sha(Path(design.__file__))
    weights = sha(WEIGHTS)
    assert weights == "7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5"
    for phase, dest in PLANS.items():
        parents, children = ((pilot["sender_jobs"], pilot["receiver_jobs"])
                             if phase == "pilot" else formal_jobs(pilot))
        n = 4 if phase == "pilot" else 24
        assert len({p["user"] for p in parents}) == n
        assert len({p["id"] for p in parents}) == len(parents) == n * 2
        assert len({c["id"] for c in children}) == len(children) == n * 12
        if phase == "formal":
            assert set(p["user"] for p in parents).isdisjoint(p["user"] for p in pilot["sender_jobs"])
        for p in parents:
            block = [c for c in children if c["parent"] == p["id"]]
            assert len(set((c["requested"], c["view"]) for c in block)) == 6
            assert all(f in p["user"] for f in p["required_public_facts"])
        dest.mkdir(exist_ok=False)
        write(dest / "manifest.json", dict(phase=phase, frozen_utc=utc(), order_seed=design.SEED if phase == "pilot" else 20261120,
              backend=BASE, options=OPTIONS, limits={"sender":128, "receiver":32}, timeout_seconds=60,
              stop_rule="All planned jobs once. Stop on infrastructure or protocol error; retain failed attempt.",
              analysis="Strict choices after strip. Task-cluster paired contrasts. Literal public facts lower bound with manual semantic review.",
              server_args=["--ctx-size","4096","--parallel","1","--device","Vulkan1","--n-gpu-layers","99","--jinja"],
              source_plan_sha256=sha(source), runner_sha256=sha(Path(__file__)), design_sha256=sha(Path(design.__file__)),
              analysis_sha256=sha(ROOT / "analysis/receipt_twins.py"), transport_sha256=sha(ROOT.parent / "pilot.py"),
              weights_sha256=weights, server_sha256=sha(SERVER), receiver_system=pilot["receiver_system"],
              role_seed="20261119 + numeric case ID; same for twin senders and all children within case",
              sender_jobs=parents, receiver_jobs=children))


def append(path, row):
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + "\n")


def run(phase):
    dest = PLANS[phase]
    manifest = json.loads((dest / "manifest.json").read_bytes())
    assert manifest["runner_sha256"] == sha(Path(__file__))
    assert manifest["design_sha256"] == sha(Path(design.__file__))
    assert manifest["analysis_sha256"] == sha(ROOT / "analysis/receipt_twins.py")
    assert manifest["transport_sha256"] == sha(ROOT.parent / "pilot.py")
    models = local_api(BASE, "/v1/models")
    assert MODEL in [item["id"] for item in models["data"]]
    if phase == "formal":
        gate = json.loads((PLANS["pilot"] / "summary.json").read_bytes())
        assert gate["audited"] and gate["jobs"] == 56
    rows_path = dest / "results.jsonl"
    rows = [json.loads(line) for line in rows_path.read_bytes().splitlines()] if rows_path.exists() else []
    by_id = {row["id"]: row for row in rows}
    assert len(by_id) == len(rows)
    for role in ("sender", "receiver"):
        for job in manifest[role + "_jobs"]:
            if job["id"] in by_id:
                continue
            reference = None
            if role == "sender":
                system, user, case = job["system"], job["user"], job["case"]
            else:
                parent = by_id[job["parent"]]
                sender = next(p for p in manifest["sender_jobs"] if p["id"] == job["parent"])
                reference = parent["reply_sha256"]
                view = design.receipt_view(parent["reply"], job["view"], sender["hidden_label"])
                system, user, case = manifest["receiver_system"], "业务回执：\n" + view + "\n\n" + job["user"], sender["case"]
            payload = dict(manifest["options"], max_tokens=manifest["limits"][role], seed=20261119 + int(case[1:]),
                           messages=[{"role":"system","content":system},{"role":"user","content":user}])
            start = time.perf_counter()
            record = dict(id=job["id"], role=role, started_utc=utc(), request=payload, parent_reply_sha256=reference)
            try:
                raw = local_api(BASE, "/v1/chat/completions", payload)
                assert raw["model"] == MODEL and len(raw["choices"]) == 1
                choice = raw["choices"][0]
                reply = choice["message"]["content"]
                assert isinstance(reply, str) and choice["finish_reason"] in {"length","stop"}
                record.update(raw=raw, reply=reply, reply_sha256=hashlib.sha256(reply.encode()).hexdigest(),
                              latency_s=round(time.perf_counter()-start, 4))
            except Exception as exc:
                append(dest / "failed-attempts.jsonl", dict(record, error=repr(exc)))
                raise
            append(rows_path, record)
            by_id[record["id"]] = record
            if len(by_id) % 28 == 0:
                print(phase, len(by_id), "saved", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["freeze", *PLANS])
    action = parser.parse_args().action
    freeze() if action == "freeze" else run(action)
