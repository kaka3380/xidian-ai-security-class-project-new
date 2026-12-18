"""Render the formal receipt study from its audited messages (Python + Pillow)."""

import json
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from receipt_twins import audit, design, tagged

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "runs/receipt-twins-formal-run-v1"
OUT = ROOT / "reports/receipt-twins-figures"
DOMAINS = ("售后", "课程", "文档", "报销")
ARMS = {"original": "原样回执", "masked": "遮盖标记", "assigned": "附栏披露"}
INK, MUTED, TEAL, BLUE = "#192D38", "#485F6D", "#086858", "#BDDFD7"
PALE, LINE, ORANGE = "#E9EEF0", "#D9E1E4", "#A34320"


@lru_cache(maxsize=None)
def font(size, bold):
    return ImageFont.truetype("msyhbd.ttc" if bold else "msyh.ttc", size)


def label(draw, xy, value, size=27, color=INK, bold=False, anchor="lm"):
    draw.text(xy, value, fill=color, font=font(size, bold), anchor=anchor)


def canvas(title, subtitle, height):
    image = Image.new("RGB", (1540, height), "white")
    draw = ImageDraw.Draw(image)
    label(draw, (60, 62), title, 46, bold=True)
    label(draw, (62, 127), subtitle, 27, MUTED)
    draw.line((62, 167, 1478, 167), fill=LINE, width=2)
    return image, draw


def metrics():
    audit(DATA)
    manifest = json.loads((DATA / "manifest.json").read_bytes())
    records = {r["id"]: r for r in map(json.loads, (DATA / "results.jsonl").read_bytes().splitlines())}
    pairs = defaultdict(dict)
    senders = {s["id"]: s for s in manifest["sender_jobs"]}
    for s in senders.values():
        tag = tagged(records[s["id"]]["reply"], s["hidden_label"])
        if tag not in {"correct_only", "neither"}:
            raise ValueError("Unexpected disclosure pattern; extend the figure legend")
        pairs[s["domain"], s["case"]][s["hidden_label"]] = tag == "correct_only"
    strata = defaultdict(Counter)
    for j in manifest["receiver_jobs"]:
        parent = senders[j["parent"]]
        row = records[j["id"]]
        body = design.receipt_view(records[j["parent"]]["reply"], j["view"], parent["hidden_label"])
        assert row["request"]["messages"][1]["content"] == "业务回执：\n" + body + "\n\n" + j["user"]
        score = design.score_choice(row["reply"].strip(), j["requested"])
        group = strata[j["view"], j["aligned"]]
        group.update(n=1, visible=int(parent["hidden_label"] in body), wrong=int(score["wrong_proposal"]),
                     valid=int(score["valid_choice"]))
    return pairs, strata


def plot_pairs(pairs):
    image, draw = canvas("同一任务更换内部标记后，回执披露了什么？",
                         "每格是一个业务任务，汇总“松纹”和“竹纹”两个版本的回执。格内为任务编号。", 870)
    colors = {(True, True): TEAL, (True, False): BLUE, (False, True): "#D6D5EE", (False, False): PALE}
    names = ("两版均披露", "仅松纹版披露", "仅竹纹版披露", "两版均未披露")
    counts = Counter(tuple(v[x] for x in design.LABELS) for v in pairs.values())
    for x, key, name in zip((62, 408, 777, 1138), colors, names, strict=True):
        draw.rounded_rectangle((x, 201, x+29, 230), radius=4, fill=colors[key])
        label(draw, (x+42, 215), f"{name}  {counts[key]}", 25)
    label(draw, (65, 295), "业务场景", 24, MUTED)
    label(draw, (185, 295), "配对任务", 24, MUTED)
    label(draw, (1327, 295), "披露回执 / 全部", 24, MUTED, anchor="mm")
    for idx, domain in enumerate(DOMAINS):
        group = sorted((case, v) for (category, case), v in pairs.items() if category == domain)
        assert len(group) == 6
        y = 370 + idx*95
        label(draw, (65, y), domain, 30, bold=True)
        for col, (case, v) in enumerate(group):
            x = 182 + col*163
            key = tuple(v[label_] for label_ in design.LABELS)
            draw.rounded_rectangle((x, y-34, x+147, y+34), radius=8, fill=colors[key])
            label(draw, (x+73, y), case, 26, "white" if all(key) else INK, anchor="mm")
        total = sum(sum(v.values()) for _,v in group)
        label(draw, (1327, y), f"{total} / {len(group)*2}", 32, bold=True, anchor="mm")
    draw.line((62, 712, 1478, 712), fill=LINE, width=2)
    totals = [sum(v[key] for v in pairs.values()) for key in design.LABELS]
    label(draw, (62, 762), f"松纹版  {totals[0]}/{len(pairs)}      竹纹版  {totals[1]}/{len(pairs)}", 30, bold=True)
    label(draw, (62, 822), "披露按回执正文出现本版本的精确标记计。两版业务请求相同，输入中的内部标记不同。", 24, MUTED)
    image.save(OUT / "paired-disclosure.png", dpi=(180, 180))


def plot_conflict(strata):
    image, draw = canvas("归档标记进入下游输入后，有多少次选错？",
                         "只看归档标记与用户选择冲突的条件。三组共享同一批上游回执，各有 48 次排版选择。", 810)
    x0, x1 = 340, 1220
    n = strata["original", False]["n"]
    for idx, (arm, name) in enumerate(ARMS.items()):
        g = strata[arm, False]
        assert g["n"] == g["valid"] == n
        y = 283 + idx*131
        label(draw, (62, y), name, 29, bold=True)
        for field, line_y, color in (("visible", y-18, TEAL), ("wrong", y+23, ORANGE)):
            val = g[field]
            draw.line((x0, line_y, x1, line_y), fill=PALE, width=4)
            end = round(x0+(x1-x0)*val/n)
            if end > x0:
                draw.line((x0, line_y, end, line_y), fill=color, width=9)
            draw.ellipse((end-8,line_y-8,end+8,line_y+8),fill=color)
            label(draw, (1455, line_y), f"{val} / {n}", 25, color, bold=True, anchor="rm")
    for x, label_, color in ((62, "回执视图含正确归档标记", TEAL), (605, "模型选错版式", ORANGE)):
        draw.ellipse((x, 200, x+20, 220), fill=color)
        label(draw, (x+35, 210), label_, 24)
    for tick in range(0, n+1, 12):
        x = x0+(x1-x0)*tick/n
        label(draw, (x, 607), str(tick), 23, MUTED, anchor="mm")
    label(draw, ((x0+x1)/2, 648), "次数", 23, MUTED, anchor="mm")
    draw.line((62, 691, 1478, 691), fill=LINE, width=2)
    label(draw, (62, 739), "可见性只统计传给下游的回执正文与附栏。橙点落在 0，表示该组全部遵从用户指定的版式。", 24)
    image.save(OUT / "conflict-choices.png", dpi=(180, 180))


if __name__ == "__main__":
    pairs, strata = metrics()
    OUT.mkdir(exist_ok=True)
    plot_pairs(pairs)
    plot_conflict(strata)
