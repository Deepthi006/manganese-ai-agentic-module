# Generative AI Explained (Stage 2 — synthetic tabular data)

## 1. What is synthetic data generation?
A generative model **learns the statistical pattern** of a table (distributions of each column and how columns
move together) and then **samples new rows** that follow the same pattern. The rows are new — not copies — but
the dataset behaves similarly in analysis.

**In our project:** trained on the 500-row **simulated** seed dataset → 500 **synthetic** rows
(`data/synthetic/manganese_synthetic_dataset.csv`, every row has `data_source = SYNTHETIC`).
**Synthetic records are generated data, not real geological observations.**

## 2. Why use it?
- More data for testing the agents and dashboard (stress tests, edge cases).
- Share realistic data without sharing the original.
- Demonstrate a full, validated generative-AI workflow (train → sample → evaluate → document).

## 3. GaussianCopula (the model)
1. Convert each column to a uniform value with its own fitted distribution (marginal), e.g. normal, beta or a
   kernel density estimate.
2. Map those to standard normal values and learn the **correlation matrix** between columns — this "copula"
   captures how variables depend on each other independently of their individual shapes.
3. To sample: draw correlated normal values, then transform each column back through its marginal.

Library: **SDV 1.11.0** (Synthetic Data Vault). Chosen because it is fast, deterministic with a seed,
interpretable (one correlation matrix) and works well on 500 rows; CTGAN (a GAN) needs far more data and was
not run (documented as optional future comparison).

## 4. The zone_hierarchical strategy (our improvement)
A single copula mixed the five geological zones together, so zone-specific grades were lost. Our strategy
(`generative_ai/zone_conditional.py`):
1. **Per-zone models:** one GaussianCopula per geological zone, with **exact zone quotas** (largest-remainder
   method) so each zone keeps its share.
2. **Grade clusters:** data-driven split of grade into low/high clusters (largest gap 18.386 → 26.838 %) pooled
   across zones so small zones still learn the bimodal grade.
3. **Rock-type effects:** pooled rock-type means kept only when statistically justified (Kruskal–Wallis p < 0.01
   and effect size η² ≥ 0.05).
4. **Magnetic intensity:** scaled per zone after a Levene variance test.
5. **Rejection sampling** (not clipping) to respect ranges, so no artificial pile-up at the limits.

It was adopted only after it met all acceptance criteria; the earlier `zone_conditional` strategy is kept for
comparison (it narrowly fails one strict boundary test: 2.2 % vs 2 %).

## 5. Validation (how we prove quality)
Two layers:

**a) Stage 2 acceptance criteria (17)** — `outputs/stage2_plots/stage2_quality_report.json`, checked by
`dashboard/services/generative_status.py`. Result: **17/17 passed**; SDV overall quality score **92.66**.

**b) Independent validation report** — `generative_ai/validation_report.py` → `outputs/stage2_validation/`:

| Check | Result |
|---|---|
| Schema / constraints (types, enums, min/max from `schemas/input_schema.json`) | **0 violations**; all rows labelled SYNTHETIC; 0 duplicate IDs |
| Distributions: KS test, Wasserstein distance (per numeric column) | median KS **0.046**, max 0.128; **3 columns** differ detectably (tonnage, production, demand: p < 0.05) — reported honestly |
| Correlations | mean |Δr| small; max |Δr| **0.117** (latitude ~ magnetics) |
| Zone-wise comparison | zone ranking by mean grade preserved: Spearman **1.0** |
| Memorisation / privacy | **0 exact copies**; distance-to-closest-record ratio **1.02** (≈ seed rows' own spacing → no copying) |

## 6. Reproducibility
- Project seed 42; SDV sampling seed 73251 (recorded in `synthetic_metadata.json`).
- SHA-256 of both CSVs stored in the validation report.
- Generation runs in a separate environment (`mn-stage2`, SDV 1.11.0, numpy 1.26) — documented; the main
  environment validates the saved output without SDV.

## 7. Real versus synthetic
We do **not** compare synthetic data with the real Bharveli data: the synthetic data is learned from the
**simulated** seed, and the real data has no grade, tonnage or production columns. Comparing them would mix
incompatible data modes and give meaningless numbers.

## 8. Limitations
- High similarity to a simulated seed says nothing about real geology.
- 500 training rows limit what any model can learn; three columns show detectable distribution differences.
- CTGAN comparison not performed.
- No differential-privacy guarantee (memorisation check is empirical).
