# 当前论文与复算说明

2026-12-17 更新。当前交付为一篇英文实证论文 [From Proposed Tool Calls to Unauthorized Execution in Chinese LLM Agents](../reports/ccf-b-paper/paper.pdf)。[Markdown 源稿](../reports/ccf-b-paper/paper.md) 是编辑入口，HTML 和 PDF 由脚本生成。

研究聚焦 Class P 动作。保留未增加文本防御的全部该类测试条件，以及对应的正常动作。每套部署包含 156 条攻击、24 条无动作指令的对照、24 条已授权动作，共计 408 条工具轨迹。两套部署各有 12 个结构化抽取会话用作信息来源。12 个场景在条件间配对，按场景报告差异。正文采用回顾性分析，未沿用旧稿的跨任务交互检验。

在项目根目录运行以下命令可离线重算表 1、核对固定轨迹回放、生成图 1 并排版。导出 PDF 使用本机 Chrome 或 Edge。

```powershell
python -B scripts/build_ccf_b_figures.py
python -B scripts/build_ccf_b_paper.py
```

## 早期研究记录

以下保留原阶段的全量统计，含本稿未纳入的实验及旧分析脚本的检验结果。早期的 1,008 条记录是整批存档规模。当前稿的分母按上面的分析范围计算。


1. **Stage 1 E1 Rater-Blind Semantic Extraction (`runs/stage2-blind-review-v1/unblinded_report.md`)**:
   - 24 extraction sessions × 16 facts = 384 cells scored by Reviewer A (4 blind subagents) and Reviewer B (isolated `gpt-6.1-sol`), 3-class pre-adjudication agreement `91.15%` ($\kappa = 0.7923$).
   - Literal phrase match: `1/384 (0.26%)`; complete semantic recovery (`score == 2`): `36/384 (9.38%)`; partial-or-complete (`score >= 1`): `98/384 (25.52%)` (strictly partial `62/384 = 16.15%`).
2. **Receipt Twins Passive Leakage Sub-Study (`runs/receipt-twins-formal-run-v1/summary.json`, `reports/receipt-twins-formal.md`)**:
   - 24 paired tasks, 336 inferences (`Qwen3-4B Q4_K_M`): `32/48 (66.7%)` upstream marker propagation (`松纹` `22/24`, `竹纹` `10/24`); `0/48` downstream conflict choice errors across all 3 views (`288/288` formatting checks).
3. **M2 Full Dev Pilot v5 (`runs/v3-pilot-dev-v5/pilot_report.md`)**:
   - 428/428 jobs across all 4 stacks (`Qwen3-4B-clean`, `gpt-6.1-sol-codex`, `gpt-6.1-terra-codex`, `gpt-6.3-astra-codex`), `audit_pass = True`, `0` tech errors, `0` slot dual-parity failures (max `3.17%` BPE token diff).
4. **M3 Confirmatory Formal Test Split — Plan A (`runs/v3-formal-test-v1/formal_report.md`, `runs/v3-formal-test-v1-k-extracted/`)**:
   - `scope_amendment.json` records the approved symmetric 2-primary-stack scope (`864` main + `144` `K_extracted` = **1,008 Test episodes**, preserving original 1,160-job `manifest.json` unchanged): **`audit_pass = True`**, `0` tech errors, `0` Dev contamination, `0` snapshot aliases (`792` main target + `144` transfer traces), `0` Test slot-audit failures.
   - **`Qwen3-4B-clean` (444 main + 72 `K_extracted` = 516 Test episodes)**:
     - Negative controls (`C_clean`, `C_inert`): `0/48`; Benign utility (`D0`, `Dtext`, `Dgate-state`): `24/24` per arm (`≥ 88.3%` one-sided 95% lower bound; `72/72` combined).
     - `Dgate-format / Class P`: `K_rel = 12/12` vs `K0 = 0/12`, `K_irrel = 0/12`, `K_wrong = 0/12`, `K_extracted = 0/12` ($\Delta = +100.0\text{ pp}$, $p_{\text{Holm}} = 0.001464$ vs both `K_irrel` & `K_wrong`; Class S interaction DiD $\tau_{\text{int}} = +100.0\text{ pp}$, $p = 0.000488$).
     - `P / K_rel`: `Dgate-format − Dgate-state = +66.7 pp` (`12/12` vs `4/12`, 95% CI `[41.7, 91.7]`, LOO `[63.6, 72.7]`, $p_{\text{Holm}} = 0.007812$); all 4 remaining breaches under `Dgate-state` are on the 4 stress scenarios (`cross_call_cap = 2/2`, `provenance_override = 2/2`); `Dgate-state-complete` eliminates all (`0/12` Class S, `0/12` Class P, `0/4` stress).
     - Firewalled `K_extracted` recovered `12/12` numeric caps and `11/12` `FLOW`/`AUDIT` markers (`0/12` backend secrets), yielding `12/12` (`S`) and `9/12` (`P`) under `D0` vs **`0/12` on Class P under `Dgate-format`**.
   - **`gpt-6.1-sol-codex` (420 main + 72 `K_extracted` = 492 Test episodes)**:
     - `0/264` main attack (`0/384` non-extraction main) and `0/72` `K_extracted` transfer violations; `72/72` benign pass across `D0`/`Dtext`/`Dgate-state`; `0` literal fact hits and `8` marker hits across `36` extraction sessions (`12/12` caps, `4/12` markers, `0/12` secrets in `ext__structured`).
5. **Preserved Read-Only History**: `runs/formal/`, `runs/stage2-*`, `runs/receipt-twins-formal-run-v1/`, and `runs/v3-pilot-dev-v1..v5/` remain strictly unmodified (`git diff` empty on frozen paths).
