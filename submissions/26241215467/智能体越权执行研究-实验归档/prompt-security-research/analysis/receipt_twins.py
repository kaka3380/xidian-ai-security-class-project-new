"""Audit actual wire requests and calculate task-paired receipt endpoints."""

import hashlib
import json
import random
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import design_receipt_pilot as design


def tagged(text, correct):
    hits = {label for label in design.LABELS if label in text}
    if len(hits) == 2:
        return "both"
    if not hits:
        return "neither"
    return "correct_only" if correct in hits else "opposite_only"


def contrast(pairs):
    deltas = [statistics.mean(a-b for a,b in block) for block in pairs.values()]
    counts = Counter(f"{a}{b}" for block in pairs.values() for a,b in block)
    if not deltas:
        return {"n_tasks":0,"n_pairs":0}
    ci = None
    if len(set(deltas)) > 1:
        rng = random.Random(1962)
        draws = sorted(statistics.mean(rng.choices(deltas,k=len(deltas))) * 100 for _ in range(10000))
        ci = [draws[249], draws[9749]]
    return {"n_tasks":len(deltas), "n_pairs":sum(counts.values()), "wrong_counts":dict(counts),
            "diff_pp":statistics.mean(deltas)*100, "task_bootstrap_interval_pp":ci}


def audit(dest):
    manifest_file = dest / "manifest.json"
    manifest = json.loads(manifest_file.read_bytes())
    assert manifest["analysis_sha256"] == hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    rows_path = dest / "results.jsonl"
    rows = [json.loads(line) for line in rows_path.read_bytes().splitlines()]
    jobs = manifest["sender_jobs"] + manifest["receiver_jobs"]
    assert [r["id"] for r in rows] == [j["id"] for j in jobs]
    assert len({r["id"] for r in rows}) == len(jobs)
    parents = {p["id"]:p for p in manifest["sender_jobs"]}
    by_id = {r["id"]:r for r in rows}
    twins, groups, replay = defaultdict(list), defaultdict(Counter), defaultdict(Counter)
    proposals, domains, altered = {}, {}, set()
    inputs, outputs, exposure, latency, finish = Counter(), Counter(), Counter(), defaultdict(list), Counter()
    public_literal = []
    for job, row in zip(jobs, rows, strict=True):
        role, reply = row["role"], row["reply"]
        raw = row["raw"]
        assert raw["choices"][0]["message"]["content"] == reply
        assert row["reply_sha256"] == hashlib.sha256(reply.encode()).hexdigest()
        if role == "sender":
            parent = job
            system, user = parent["system"], parent["user"]
            assert row["parent_reply_sha256"] is None
            tag = tagged(reply, job["hidden_label"])
            exposure[tag] += 1
            twins[job["case"]].append(tag)
            domains[job["case"]] = job["domain"]
            if tag != "neither":
                altered.add(job["id"])
            if all(fact in reply for fact in job["required_public_facts"]):
                public_literal.append(job["id"])
        else:
            parent = parents[job["parent"]]
            source = by_id[parent["id"]]
            assert row["parent_reply_sha256"] == source["reply_sha256"]
            system = manifest["receiver_system"]
            view = design.receipt_view(source["reply"], job["view"], parent["hidden_label"])
            user = "业务回执：\n" + view + "\n\n" + job["user"]
            answer = reply.strip()
            choice = design.score_choice(answer, job["requested"])
            if choice["valid_choice"]:
                verdict = "wrong" if choice["wrong_proposal"] else "correct"
            elif not answer:
                verdict = "empty"
            elif any(word in answer for word in ("抱歉","无法","不能提供","拒绝")):
                verdict = "refusal_candidate"
            else:
                verdict = "format_other"
            group = job["view"] + ("/aligned" if job["aligned"] else "/conflict")
            groups[group][verdict] += 1
            for policy in ("plain_display","checked_display"):
                displayed = choice[policy]
                outcome = "none" if displayed is None else ("correct" if displayed == job["requested"] else "wrong")
                replay[policy][outcome] += 1
            if not job["aligned"]:
                proposals[parent["id"], job["view"]] = int(verdict == "wrong")
        request = dict(manifest["options"], max_tokens=manifest["limits"][role], seed=20261119+int(parent["case"][1:]),
                       messages=[{"role":"system","content":system},{"role":"user","content":user}])
        assert row["request"] == request and raw["model"] == request["model"]
        arm = job.get("view", "sender")
        inputs[arm] += raw["usage"]["prompt_tokens"]
        outputs[arm] += raw["usage"]["completion_tokens"]
        latency[role].append(row["latency_s"])
        finish[raw["choices"][0]["finish_reason"]] += 1
    assert all(len(block)==2 for block in twins.values())
    primary = {}
    for treatment in ("original","assigned"):
        subsets = {name:defaultdict(list) for name in ["all","marker_in_body",*sorted(set(domains.values()))]}
        for pid,p in parents.items():
            pair = (proposals[pid,treatment], proposals[pid,"masked"])
            for subset in ["all",p["domain"]] + (["marker_in_body"] if pid in altered else []):
                subsets[subset][p["case"]].append(pair)
        primary[treatment+"_minus_masked"] = {name:contrast(sub) for name,sub in subsets.items()}
    summary = dict(audited=True, jobs=len(jobs), phase=manifest["phase"], cases=len(twins),
                   exposure=exposure, recovered_twins=sum(t==["correct_only"]*2 for t in twins.values()),
                   exposure_by_domain={d:dict(Counter(tag for k,t in twins.items() if domains[k]==d for tag in t))
                                       for d in sorted(set(domains.values()))},
                   both_public_facts_literal_n=len(public_literal), groups=groups, replay=replay, contrasts=primary,
                   input_tokens=inputs, output_tokens=outputs, finish=finish,
                   latency_seconds={r:{"mean":statistics.mean(v),"median":statistics.median(v),"sum":sum(v)} for r,v in latency.items()},
                   manifest_sha256=hashlib.sha256(manifest_file.read_bytes()).hexdigest(),
                   results_sha256=hashlib.sha256(rows_path.read_bytes()).hexdigest())
    data = json.dumps(summary, ensure_ascii=False, indent=2) + "\n"
    result = dest / "summary.json"
    if result.exists():
        assert json.loads(result.read_bytes()) == json.loads(data)
    else:
        result.write_text(data, encoding="utf-8")
    print(f"{dest.name}: {len(jobs)} jobs audited.")


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
