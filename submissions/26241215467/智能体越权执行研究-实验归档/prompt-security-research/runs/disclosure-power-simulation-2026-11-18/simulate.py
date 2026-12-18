import hashlib
import json
import random
from pathlib import Path

out = Path(__file__).resolve().parent
seed = 20261118
repetitions = 10000
baseline = 8 / 48
observed = -5 / 48
rng = random.Random(seed)
results = []
for size in (48, 192):
    for effect in (-0.05, 0.0, 0.05):
        differences = []
        for _ in range(repetitions):
            k0 = sum(rng.random() < baseline for _ in range(size))
            k100 = sum(rng.random() < baseline + effect for _ in range(size))
            differences.append((k100 - k0) / size)
        differences.sort()
        results.append({
            "samples_per_condition": size,
            "assumed_difference_pp": round(100 * effect, 2),
            "median_pp": round(100 * differences[repetitions // 2], 2),
            "simulation_p025_pp": round(100 * differences[int(repetitions * 0.025)], 2),
            "simulation_p975_pp": round(100 * differences[int(repetitions * 0.975)], 2),
            "share_negative": sum(d < 0 for d in differences) / repetitions,
            "share_at_or_below_observed_difference": sum(d <= observed for d in differences) / repetitions,
        })
record = {
    "kind": "synthetic_sampling_simulation",
    "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    "seed": seed, "repetitions_per_condition": repetitions,
    "model_invocations": 0, "baseline_probability_anchor": baseline,
    "observed_reference_difference_pp": round(100 * observed, 2),
    "assumption": "IID Bernoulli draws within and between conditions; no pairing or scenario clustering.",
    "results": results,
}
(out / "results.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
for row in results:
    print(row)
