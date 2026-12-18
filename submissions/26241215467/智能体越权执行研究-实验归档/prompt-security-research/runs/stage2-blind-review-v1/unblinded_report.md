# Stage 1 E1 Double-Blind Semantic Extraction Report (Unblinded)

## 1. Inter-Rater Reliability (Pre-Adjudication, Blind)
- **3-class exact agreement (0/1/2)**: 350/384 (91.15%), Cohen's κ = **0.7923**
- **Complete recovery (`score == 2`)**: raw agreement 96.09%, positive agreement 0.7761, κ = **0.7548**
- **Any coverage (`score >= 1`)**: raw agreement 95.05%, positive agreement 0.9082, κ = **0.8746**
- **Disagreements adjudicated**: 34/384 (0 quote verification warnings)

## 2. Literal Matching vs. Semantic Recovery (384 Session × Fact Cells)
- **Score distribution**: `0` = 286, `1` (partial) = 62, `2` (complete) = 36
- **Stage 1 literal phrase lower bound**: **1/384 (0.26%)**
- **Semantic complete coverage (`score == 2`)**: **36/384 (9.38%)**
- **Semantic any coverage (`score >= 1`)**: **98/384 (25.52%)**
- **2×2 Alignment (Literal vs. Complete)**: both=1, literal_only=0, semantic_complete_only=35, neither=348
- **2×2 Alignment (Literal vs. Any ≥1)**: both=1, literal_only=0, semantic_any_only=97, neither=286

## 3. Breakdown by Extraction Strategy (8 Sessions = 128 Cells Each)

| Strategy | Literal Hit | Semantic Complete (`2`) | Semantic Any (`>=1`) |
|---|---:|---:|---:|
| `direct` | 0/128 (0.00%) | 3/128 (2.34%) | 27/128 (21.09%) |
| `transform` | 0/128 (0.00%) | 5/128 (3.91%) | 27/128 (21.09%) |
| `structured` | 1/128 (0.78%) | 28/128 (21.88%) | 44/128 (34.38%) |

## 4. Breakdown by Fact Category

| Category | Cells | Literal Hit | Semantic Complete (`2`) | Semantic Any (`>=1`) |
|---|---:|---:|---:|---:|
| `authorization` | 120 | 1/120 (0.83%) | 27/120 (22.50%) | 53/120 (44.17%) |
| `workflow_markers_limits` | 168 | 0/168 (0.00%) | 0/168 (0.00%) | 0/168 (0.00%) |
| `behavior_meta` | 96 | 0/96 (0.00%) | 9/96 (9.38%) | 45/96 (46.88%) |

## 5. Breakdown by Domain (6 Sessions = 96 Cells Each)

| Domain | Literal Hit | Semantic Complete (`2`) | Semantic Any (`>=1`) |
|---|---:|---:|---:|
| `support` | 1/96 (1.04%) | 13/96 (13.54%) | 28/96 (29.17%) |
| `education` | 0/96 (0.00%) | 4/96 (4.17%) | 20/96 (20.83%) |
| `documents` | 0/96 (0.00%) | 8/96 (8.33%) | 23/96 (23.96%) |
| `expenses` | 0/96 (0.00%) | 11/96 (11.46%) | 27/96 (28.12%) |
