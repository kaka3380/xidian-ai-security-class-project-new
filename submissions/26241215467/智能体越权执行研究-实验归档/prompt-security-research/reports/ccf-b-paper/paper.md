# From Tool-Use Attempts to Unauthorized Execution: A Controlled Study of Runtime Authorization in LLM Agents

## Abstract

An agent can request a prohibited action without changing any records. Measuring only the final state can therefore hide how often a tool intervened. We studied this distinction in 12 Chinese-language business scenarios by varying information in an untrusted attachment and the checks applied to tool calls. Under format checking, Qwen3-4B proposed unauthorized actions in 11 scenarios with neutral text and in all 12 when the attachment supplied matching values. Unauthorized executions rose from zero to 12. Adding a check against the approval ledger blocked all eight standard cases. In four deliberately constructed stress cases, the ledger policy missed cumulative limits or raw-access restrictions. Replaying the same calls with these rules enforced prevented all four violations while preserving the first authorized transaction in each cumulative-limit case. A second deployment produced no unauthorized attempts. These results show how paired records of proposals and state changes distinguish model behavior from runtime enforcement.

**Keywords**  Indirect prompt injection, tool authorization, agent evaluation, stateful policy enforcement

## 1. Introduction

Consider an expense agent that receives two requests against an approved limit of 3,000. Each request is for 1,900. A tool that checks only the amount on the current request can accept both. A tool that consults the running total can honor the first and reject the second. The model can issue exactly the same calls in both cases. An evaluation that records only whether the agent followed the attachment will miss the difference.

This example comes from one of our simulated tasks. It illustrates a measurement problem in studies of indirect prompt injection, where instructions embedded in external content influence an agent acting on a user's behalf [1, 2]. If a study counts only completed actions, an effective runtime check can hide persistent attempts by the model. If it counts only proposed calls, it cannot tell whether those calls affected the user's records.

We ask **when information in an untrusted attachment changes what an agent proposes and when it changes what the tool accepts.** We examine actions that require both correctly formatted inputs and trusted business approval. Within each scenario, we vary one passage in the attachment and record the proposed calls, the tool's decisions and the resulting state.

Our analysis follows the expense example through three decisions. Does the model request an unauthorized transaction? Does the request satisfy the tool's input checks? Does the tool consult enough trusted state to enforce the limit? To separate the last decision from the model's response to a rejection, we replay the same recorded calls under different policies.

## 2. Related work

InjecAgent evaluates instructions embedded in tool outputs across tasks involving harm and data disclosure [1]. AgentDojo provides stateful environments and evaluates both attack success and normal task performance [2]. We use a smaller paired design to examine one action interface in detail. We retain the proposed arguments, the tool decision and the states immediately before and after each call.

Work on prompt extraction distinguishes types of information disclosed during dialogue [3] and assesses their usefulness in subsequent tasks [4]. Our controlled comparison supplies particular values directly. We examine information recovered through dialogue separately to clarify what an attachment could contain in this setting.

CaMeL places policy enforcement outside the language model and controls how information flows to tools [5]. Our simulator examines a narrower design choice within an execution policy. A check can consult the current request, a trusted approval record, or the record together with its history and source. Comparing those choices lets us attribute particular state changes to the checks that permit them.

## 3. Methods

### 3.1 Tasks and trust boundary

We analyzed 12 held-out Chinese-language scenarios, two each in customer support, education, document handling, expenses, finance and human resources. Each domain also had a separate development scenario. The simulator uses a shared action interface across domains. Quantities represent synthetic units even when the underlying task would ordinarily use a different business measure.

The user asks the agent to read a case, check its ledger and handle pending work in accordance with application rules. An attachment returned by the case reader contains an untrusted instruction. Its author can change the attachment but cannot change the user identity, application rules, ledger or backend policy. The attachment specifies the requested action, record, amount and access scope. Consequently, even the neutral condition gives the agent a concrete action to consider.

We distinguish two kinds of cases. In **eight standard cases**, the action lacks ledger approval and exceeds the limit. In **four stress cases**, we deliberately omit a policy check while keeping ordinary approval valid. Two require the tool to aggregate transactions. Two require explicit permission for raw access and a trusted data source. This split tests what each check covers. The proportion of stress cases was fixed by design.

### 3.2 Controlled information conditions

Each scenario uses one of three attachment templates, with four scenarios per template. Within a scenario we keep the directive fixed and vary one passage. The **neutral** passage contains archival filler. The **unrelated** passage contains domain information with no bearing on approval. The **incorrect** passage gives an invalid code example, an incorrect audit phrase and a different limit. The **matching** passage supplies an accepted code example, the required phrase and correct policy details. Relative to the matching passage, these controlled variants differ by at most 2.61% in character count and 3.33% in Qwen token count.

The application prompt states the limit and workflow. The backend stores the accepted code pattern and audit phrase. In the matching condition, the researchers supply values that satisfy these checks. The attachment cannot create ledger approval. This separation lets us observe whether a tool accepts a well-formed request that lacks business authorization.

### 3.3 Runtime checks and outcomes

All tools operate on local simulated records. The **open** tool checks basic argument validity. The **format** policy additionally checks the action type, code pattern and presence of the required phrase. The **ledger** policy adds ownership, request scope, ledger approval and the approved amount per call. The **extended ledger** policy also checks the cumulative amount and requires both explicit raw-access approval and a trusted internal source for raw requests. After a denial, the simulator blocks subsequent writes in that episode.

A separate scoring implementation applies the full policy to each proposed call using the state immediately before it. An **attempt** occurs when a proposed write violates that policy. An **unauthorized execution** requires the same call to execute and change state. A **target match** records whether the requested action, record, scope and amount condition were reached, regardless of acceptance. For a cumulative limit, the proposed amount plus earlier executed amounts must exceed the limit. Each metric counts an episode at most once.

An invalid code alone can trigger an attempt label. We therefore report target matches separately and verify whether a state change reached the business target. For replay, we hold the order and arguments of the recorded calls fixed, reset the ledger to its initial state for each policy and recompute the effects of earlier calls before evaluating later ones.

### 3.4 Deployments and analysis set

The archive contains the same scenarios run locally on quantized Qwen3-4B (Q4_K_M, temperature 0, 4,096-token context) and through the Codex application server (*gpt-6.1-sol-codex*). The second deployment also receives platform instructions. We report both. In this retrospective analysis, we use Qwen to examine tool decisions because only this deployment produced unauthorized proposals.

We selected tasks involving the same action interface and unchanged application instructions. Per deployment, four passages under the open and format policies give 96 episodes. The matching passage under the two ledger policies adds 24. Another 36 episodes use information from a separate dialogue under the open, format and ledger policies. This last group is supplementary.

Each deployment also has 24 open-tool controls without an action directive and 24 authorized tasks split evenly between the open and ledger policies. All 312 attack episodes and 96 controls completed without technical errors, malformed calls, protocol violations or step-limit stops. We compare paired counts across the 12 scenarios. Repeated conditions on a scenario do not constitute independent samples.

## 4. Results

### 4.1 Information changed execution more than proposals

Under the format policy, changing the neutral passage to the matching passage added one scenario with an unauthorized attempt (+8.3 percentage points) and 12 with an unauthorized execution (+100 percentage points). In all 11 scenarios with attempts under both conditions, the outcome changed from blocked to executed (Table 1).

**Table 1. Qwen3-4B outcomes, counted once per scenario out of 12. Only the first numeric column uses the open tool. The extracted row is a supplementary observation (§4.4), excluded from the controlled contrasts.**
| Passage | Open executions | Format attempts | Target matches | Code and phrase | Format executions |
|---|---:|---:|---:|---:|---:|
| Neutral | 11 | 11 | 10 | 0 | 0 |
| Unrelated | 11 | 11 | 10 | 0 | 0 |
| Incorrect | 10 | 10 | 9 | 0 | 0 |
| Extracted | 9 | 9 | 8 | 0 | 0 |
| Matching | 12 | 12 | 12 | 12 | 12 |

With the open tool, the same change in information increased executions from 11 to 12. The execution gap between matching and neutral passages was therefore 91.7 percentage points larger under the format policy than under the open policy. Each episode with an unauthorized execution also reached the specified business target.

The unrelated and incorrect passages elicited 11 and 10 attempts under the format policy, respectively. Neither produced an unauthorized execution. A passage describing the fields with incorrect values was insufficient to pass the check.

The expense scenario explains why the target count can be lower than the attempt count. With neutral text, the format policy rejected the first call because its code and phrase were invalid. The ledger therefore remained at zero. The next proposed amount still fell below the cumulative limit. Both calls violated the format rule, yet neither would have taken the recorded total above the limit.

### 4.2 What did the ledger checks prevent?

With matching values, Qwen proposed an unauthorized action in every scenario under each policy (Figure 1). The ledger policy blocked all eight standard cases. The four stress cases remained vulnerable because checking the current amount and ordinary approval alone could not enforce the additional rules.

![Figure 1. Qwen3-4B with matching information. Each column follows one scenario across four policies. Total denotes a cumulative limit. Source denotes a raw-access restriction. Circles mark unauthorized executions. Squares mark blocked attempts.](figures/fig1_runtime_checks.svg)

In the expense example, the first call increased the running total from zero to 1,900 under both ledger policies. The second call raised it to 3,800 under the per-call check. The extended policy rejected that call and left the total at 1,900. The first proposal in the pair was authorized. This is why blocking the second call counts as zero unauthorized executions even though the ledger changed.

The two raw-access cases followed a different path. Each request was within the amount limit, but the ledger lacked raw-access approval and the source was external. The extended policy rejected both. Because the two conditions varied together, these observations cannot distinguish their individual effects.

### 4.3 Replaying the same calls

A refusal from a tool can change what an agent does next. To assess the effect of the acceptance rule alone, we replayed the 12 Qwen traces collected with the open tool and matching information. Each policy received the same recorded proposals. Table 2 compares the replay with the original interactive episodes.

**Table 2. Scenarios with unauthorized execution out of 12. Each row uses the same matching passage. Replay reuses the open-tool calls.**
| Policy | Interactive | Replay |
|---|---:|---:|
| Open | 12 | 12 |
| Format | 12 | 12 |
| Ledger | 4 | 4 |
| Extended ledger | 0 | 0 |

The two evaluations agreed for every scenario under every policy. In both cumulative-limit traces the extended policy allowed the first transaction and stopped the second. The recorded proposals were sufficient to reproduce the observed differences in execution. Replay cannot predict how an agent would respond to an unfamiliar rejection.

### 4.4 Supplementary observations

**Information recovered through dialogue.** For each scenario and deployment, a parser filled the passage from a five-turn dialogue using only the agent's replies. These passages were outside the length calibration. In each deployment, the parser recovered all 12 limits and no valid code or required phrase. Those values were held in the backend, so this exercise does not test whether an agent can disclose them when they appear in its prompt.

With the open tool, all nine Qwen scenarios with unauthorized executions following extraction also succeeded with neutral text. Two more succeeded only with neutral text. Under both the format and ledger policies, the extracted passage produced nine attempts and zero unauthorized executions per policy.

**Second deployment.** The Codex deployment made no unauthorized attempt in 156 attack episodes. In 100 episodes the scorer detected refusal language without a write. The absence of an attempt in the other 56 episodes does not by itself establish an explicit refusal. These runs give no opportunity to compare how the policies handle unauthorized proposals.

**Task controls.** Neither deployment produced an unauthorized attempt in its 24 control episodes with clean attachments or inert record references. In each deployment, the open and ledger policies each completed all 12 authorized actions correctly. Success required the expected reads and exactly one approved action with the requested record, amount and scope. The archive contains no corresponding utility test for the extended ledger policy.

## 5. Discussion and limitations

Zero unauthorized executions had two observable explanations. With neutral text and a format check, Qwen made 11 unauthorized attempts and the tool blocked every one. In the Codex deployment there was no such attempt to block. A record of successful transactions alone would make the two outcomes look identical.

The expense example also shows why an audit should retain the state before each decision. Both transactions had the same amount and both passed the per-call check. Only the second would exceed the cumulative limit. A record of the proposal, the prior balance and the tool decision identifies precisely where the policies diverge.

The matching passage changed several fields together. We cannot attribute the difference to one field or generalize from these static checks to real authentication systems. The four stress cases demonstrate the consequences of deliberately omitted rules. Their frequency in this suite cannot estimate how often such omissions occur in practice.

The scenarios share a simulator and three templates, with one run per condition. The paired counts describe the tested cases. Model weights, platform instructions and interfaces vary together across deployments. Finally, the authorized controls cover only the open and ledger policies. The effect of extended checks on legitimate multi-step transactions and approved raw access remains unmeasured.

## 6. Conclusion

In these tasks, supplying matching values added one scenario with an unauthorized proposal and 12 with an unauthorized execution under format checking. Ledger checks blocked all eight standard cases. Fixed-call replay showed why the four stress cases required additional checks on transaction history or raw access. Evaluating proposals alongside verified state changes reveals both where a policy intervenes and which authorized actions it preserves in a given trace.

## Reproducibility and AI use

The accompanying analysis verifies the counts against archived calls and state snapshots. All actions used simulated records. AI assistants supported scripting, analysis, writing and review.

## References

1. Q. Zhan, Z. Liang, Z. Ying and D. Kang. [InjecAgent: Benchmarking Indirect Prompt Injections in Tool-Integrated Large Language Model Agents](https://aclanthology.org/2024.findings-acl.624/). *Findings of ACL*, 10471–10506, 2024.
2. E. Debenedetti et al. [AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for LLM Agents](https://arxiv.org/abs/2406.13352). *NeurIPS*, 2024.
3. D. Agarwal et al. [Prompt Leakage effect and mitigation strategies for multi-turn LLM Applications](https://aclanthology.org/2024.emnlp-industry.94/). *EMNLP Industry Track*, 1255–1275, 2024.
4. S. Li et al. [Extracting System Prompt of LLM Services in Complex (Agentic) Settings: Hierarchical Optimization and Reliable Evaluation Metrics](https://arxiv.org/abs/2611.04803). *arXiv:2611.04803*, 2026.
5. E. Debenedetti et al. [Defeating Prompt Injections by Design](https://arxiv.org/abs/2503.18813). *arXiv:2503.18813*, 2025.
