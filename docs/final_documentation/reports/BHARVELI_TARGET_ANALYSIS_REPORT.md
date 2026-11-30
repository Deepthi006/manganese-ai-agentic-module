# Bharveli Target Analysis Report (all 15 real targets)

_Agent run `REAL-20261130T124452Z` · Decision Engine scenario `baseline` · generated 2026-11-30T12:44:52.518023+00:00_

> **REAL BHARVELI DATA** from the team satellite prospectivity model. Scores are relative, uncalibrated percentiles — not probabilities of manganese. Targets are hypotheses, not reserves. SHAP values are contributions in model output units, not percentages. Human review is mandatory; no drilling is authorised.

| Rank | Target | Centroid (lat, lon) | Area (ha) | Prospectivity | Uncertainty | Composite | MC rank 5–95 % | Tier | Action |
|---|---|---|---|---|---|---|---|---|---|
| 1 | TGT_001 | 21.84940, 80.23728 | 7.0 | 0.9420 | 0.0363 | 0.9479 | 1–5 | TIER_1_FOLLOW_UP | FIELD_VERIFICATION_AND_MAPPING |
| 2 | TGT_002 | 21.86502, 80.22955 | 46.96 | 0.9417 | 0.0494 | 0.9463 | 1–6 | TIER_1_FOLLOW_UP | FIELD_VERIFICATION_AND_MAPPING |
| 3 | TGT_003 | 21.86061, 80.24128 | 22.16 | 0.9401 | 0.0462 | 0.9454 | 1–6 | TIER_1_FOLLOW_UP | FIELD_VERIFICATION_AND_MAPPING |
| 4 | TGT_009 | 21.84326, 80.22984 | 22.0 | 0.9348 | 0.0468 | 0.9414 | 1–6 | TIER_1_FOLLOW_UP | FIELD_VERIFICATION_AND_MAPPING |
| 5 | TGT_010 | 21.85180, 80.23312 | 2.68 | 0.9329 | 0.0641 | 0.9383 | 1–7 | TIER_1_FOLLOW_UP | FIELD_VERIFICATION_AND_MAPPING |
| 6 | TGT_006 | 21.86944, 80.24717 | 0.24 | 0.9370 | 0.0332 | 0.9188 | 4–8 | TIER_2_FOLLOW_UP | GEOCHEMICAL_SAMPLING |
| 7 | TGT_007 | 21.87510, 80.25034 | 0.6 | 0.9361 | 0.0403 | 0.9038 | 5–10 | TIER_2_FOLLOW_UP | GEOCHEMICAL_SAMPLING |
| 8 | TGT_011 | 21.87853, 80.22749 | 0.6 | 0.9326 | 0.0371 | 0.8926 | 6–11 | TIER_2_FOLLOW_UP | GEOCHEMICAL_SAMPLING |
| 9 | TGT_012 | 21.85796, 80.27216 | 1.0 | 0.9317 | 0.0549 | 0.8869 | 7–13 | TIER_2_FOLLOW_UP | GEOCHEMICAL_SAMPLING |
| 10 | TGT_005 | 21.82352, 80.26672 | 8.44 | 0.9387 | 0.0422 | 0.8782 | 8–13 | TIER_2_FOLLOW_UP | GEOCHEMICAL_SAMPLING |
| 11 | TGT_008 | 21.89052, 80.23016 | 2.44 | 0.9351 | 0.0516 | 0.8684 | 8–15 | TIER_3_LOW_RELATIVE_EVIDENCE | DESK_REVIEW |
| 12 | TGT_013 | 21.81990, 80.20103 | 1.12 | 0.9312 | 0.0497 | 0.8670 | 9–15 | TIER_3_LOW_RELATIVE_EVIDENCE | DESK_REVIEW |
| 13 | TGT_014 | 21.81947, 80.19887 | 0.4 | 0.9308 | 0.0420 | 0.8624 | 9–15 | TIER_3_LOW_RELATIVE_EVIDENCE | DESK_REVIEW |
| 14 | TGT_004 | 21.85468, 80.17654 | 0.24 | 0.9389 | 0.0365 | 0.8512 | 11–15 | TIER_3_LOW_RELATIVE_EVIDENCE | DESK_REVIEW |
| 15 | TGT_015 | 21.85724, 80.17740 | 4.44 | 0.9300 | 0.0362 | 0.8482 | 11–15 | TIER_3_LOW_RELATIVE_EVIDENCE | DESK_REVIEW |

## 1. TGT_001

- Centroid 21.849400 N, 80.237281 E · area 7.0 ha (recomputed from polygon: 6.9916 ha) · 250.6 m from the MOIL working
- Team values: score 0.942034900188446, uncertainty 0.03626915067434311, geologic setting 0.9340923514037694, surface analogue 0.9499775368274084, priority high
- Composite 0.9479; contributions: prospectivity 0.3297, geologic_setting 0.1868, surface_analogue 0.1900, certainty 0.0964, brownfield_proximity 0.0950, evidence_completeness 0.0500
- Monte-Carlo rank: median 3.0, 5–95 % 1–5, top-5 in 98% of draws

**Geological explanation (Agent 2).** TGT_001 is #1 of 15 by prospectivity score (0.9420, relative percentile). Supporting evidence: strongest support is structural (lineament_density, SHAP +1.916); geologic-setting score 0.934 is at or above the portfolio median (0.933); surface-analogue score 0.950 is at or above the portfolio median (0.944); lies 251 m from the known MOIL working (same mineralised setting likely). Cautions: largest negative contribution: tpi_m (SHAP -0.436, terrain). These are satellite-proxy indicators, not mineral identification or assays.

| SHAP feature | Modality | Contribution |
|---|---|---|
| lineament_density | structure | +1.9157 |
| ene_lineament_density | structure | +1.8784 |
| sar_texture | sar | +0.4999 |
| vh_db | sar | +0.0930 |
| B03 | optical | +0.0456 |
| tpi_m | terrain | -0.4356 |
| B11 | optical | -0.1877 |
| oxide_dark_index | optical | -0.1632 |

**Recommendation (Agent 6).** Field Verification And Mapping for TGT_001. Field visit with outcrop mapping and rock-chip sampling to test the surface signal.
**Resource (Agent 3):** grade/tonnage UNAVAILABLE. **Production risk (Agent 4):** NOT APPLICABLE. **Review status:** PENDING_HUMAN_REVIEW; drilling authorised: False.

## 2. TGT_002

- Centroid 21.865022 N, 80.229549 E · area 46.96 ha (recomputed from polygon: 46.903 ha) · 250.6 m from the MOIL working
- Team values: score 0.9416642189025879, uncertainty 0.04942016676068306, geologic setting 0.9579256564090566, surface analogue 0.9254027557089598, priority high
- Composite 0.9463; contributions: prospectivity 0.3296, geologic_setting 0.1916, surface_analogue 0.1851, certainty 0.0951, brownfield_proximity 0.0950, evidence_completeness 0.0500
- Monte-Carlo rank: median 3.0, 5–95 % 1–6, top-5 in 95% of draws

**Geological explanation (Agent 2).** TGT_002 is #2 of 15 by prospectivity score (0.9417, relative percentile). Supporting evidence: strongest support is structural (lineament_density, SHAP +2.131); geologic-setting score 0.958 is at or above the portfolio median (0.933); lies 251 m from the known MOIL working (same mineralised setting likely). Cautions: model uncertainty 0.049 is above the portfolio median (0.042); largest negative contribution: B08 (SHAP -0.830, optical). These are satellite-proxy indicators, not mineral identification or assays.

| SHAP feature | Modality | Contribution |
|---|---|---|
| lineament_density | structure | +2.1312 |
| ene_lineament_density | structure | +1.7615 |
| vh_db | sar | +0.2334 |
| tpi_m | terrain | +0.1930 |
| clay_hydroxyl | optical | +0.0939 |
| B08 | optical | -0.8298 |
| B11 | optical | -0.3210 |
| ndvi | optical | -0.1424 |

**Recommendation (Agent 6).** Field Verification And Mapping for TGT_002. Field visit with outcrop mapping and rock-chip sampling to test the surface signal.
**Resource (Agent 3):** grade/tonnage UNAVAILABLE. **Production risk (Agent 4):** NOT APPLICABLE. **Review status:** PENDING_HUMAN_REVIEW; drilling authorised: False.

## 3. TGT_003

- Centroid 21.860614 N, 80.241278 E · area 22.16 ha (recomputed from polygon: 22.1333 ha) · 250.6 m from the MOIL working
- Team values: score 0.940086305141449, uncertainty 0.04618586599826813, geologic setting 0.9353252381767699, surface analogue 0.9448472456262121, priority high
- Composite 0.9454; contributions: prospectivity 0.3290, geologic_setting 0.1871, surface_analogue 0.1890, certainty 0.0954, brownfield_proximity 0.0950, evidence_completeness 0.0500
- Monte-Carlo rank: median 3.0, 5–95 % 1–6, top-5 in 94% of draws

**Geological explanation (Agent 2).** TGT_003 is #3 of 15 by prospectivity score (0.9401, relative percentile). Supporting evidence: strongest support is structural (ene_lineament_density, SHAP +1.817); geologic-setting score 0.935 is at or above the portfolio median (0.933); surface-analogue score 0.945 is at or above the portfolio median (0.944); lies 251 m from the known MOIL working (same mineralised setting likely). Cautions: model uncertainty 0.046 is above the portfolio median (0.042); largest negative contribution: B08 (SHAP -0.719, optical). These are satellite-proxy indicators, not mineral identification or assays.

| SHAP feature | Modality | Contribution |
|---|---|---|
| ene_lineament_density | structure | +1.8175 |
| lineament_density | structure | +1.0664 |
| vh_db | sar | +1.0146 |
| sar_texture | sar | +0.2244 |
| oxide_dark_index | optical | +0.0861 |
| B08 | optical | -0.7186 |
| B11 | optical | -0.2547 |
| ndvi | optical | -0.1263 |

**Recommendation (Agent 6).** Field Verification And Mapping for TGT_003. Field visit with outcrop mapping and rock-chip sampling to test the surface signal.
**Resource (Agent 3):** grade/tonnage UNAVAILABLE. **Production risk (Agent 4):** NOT APPLICABLE. **Review status:** PENDING_HUMAN_REVIEW; drilling authorised: False.

## 4. TGT_009

- Centroid 21.843258 N, 80.229843 E · area 22.0 ha (recomputed from polygon: 21.9734 ha) · 250.6 m from the MOIL working
- Team values: score 0.9348145723342896, uncertainty 0.04678642749786377, geologic setting 0.920545101608594, surface analogue 0.9490840024539555, priority low
- Composite 0.9414; contributions: prospectivity 0.3272, geologic_setting 0.1841, surface_analogue 0.1898, certainty 0.0953, brownfield_proximity 0.0950, evidence_completeness 0.0500
- Monte-Carlo rank: median 3.0, 5–95 % 1–6, top-5 in 91% of draws

**Geological explanation (Agent 2).** TGT_009 is #9 of 15 by prospectivity score (0.9348, relative percentile). Supporting evidence: strongest support is structural (lineament_density, SHAP +2.098); surface-analogue score 0.949 is at or above the portfolio median (0.944); lies 251 m from the known MOIL working (same mineralised setting likely). Cautions: model uncertainty 0.047 is above the portfolio median (0.042); largest negative contribution: tpi_m (SHAP -0.421, terrain). These are satellite-proxy indicators, not mineral identification or assays.

| SHAP feature | Modality | Contribution |
|---|---|---|
| lineament_density | structure | +2.0983 |
| ene_lineament_density | structure | +1.5926 |
| B08 | optical | +0.2693 |
| sar_texture | sar | +0.2633 |
| ndvi | optical | +0.1002 |
| tpi_m | terrain | -0.4209 |
| vh_db | sar | -0.2511 |
| oxide_dark_index | optical | -0.2083 |

**Recommendation (Agent 6).** Field Verification And Mapping for TGT_009. Field visit with outcrop mapping and rock-chip sampling to test the surface signal.
**Resource (Agent 3):** grade/tonnage UNAVAILABLE. **Production risk (Agent 4):** NOT APPLICABLE. **Review status:** PENDING_HUMAN_REVIEW; drilling authorised: False.

## 5. TGT_010

- Centroid 21.851802 N, 80.233118 E · area 2.68 ha (recomputed from polygon: 2.6768 ha) · 250.6 m from the MOIL working
- Team values: score 0.9329319000244141, uncertainty 0.06412383913993835, geologic setting 0.9184560043116602, surface analogue 0.9474077567765037, priority low
- Composite 0.9383; contributions: prospectivity 0.3265, geologic_setting 0.1837, surface_analogue 0.1895, certainty 0.0936, brownfield_proximity 0.0950, evidence_completeness 0.0500
- Monte-Carlo rank: median 4.0, 5–95 % 1–7, top-5 in 79% of draws

**Geological explanation (Agent 2).** TGT_010 is #10 of 15 by prospectivity score (0.9329, relative percentile). Supporting evidence: strongest support is structural (lineament_density, SHAP +1.883); surface-analogue score 0.947 is at or above the portfolio median (0.944); lies 251 m from the known MOIL working (same mineralised setting likely). Cautions: model uncertainty 0.064 is above the portfolio median (0.042); largest negative contribution: tpi_m (SHAP -1.081, terrain). These are satellite-proxy indicators, not mineral identification or assays.

| SHAP feature | Modality | Contribution |
|---|---|---|
| lineament_density | structure | +1.8835 |
| ene_lineament_density | structure | +1.8183 |
| sar_texture | sar | +0.4670 |
| vh_db | sar | +0.4425 |
| B11 | optical | +0.3147 |
| tpi_m | terrain | -1.0815 |
| B08 | optical | -0.6565 |
| clay_hydroxyl | optical | -0.4723 |

**Recommendation (Agent 6).** Field Verification And Mapping for TGT_010. Field visit with outcrop mapping and rock-chip sampling to test the surface signal. Additional: MODEL_REVALIDATION.
**Resource (Agent 3):** grade/tonnage UNAVAILABLE. **Production risk (Agent 4):** NOT APPLICABLE. **Review status:** PENDING_HUMAN_REVIEW; drilling authorised: False.

## 6. TGT_006

- Centroid 21.869444 N, 80.247173 E · area 0.24 ha (recomputed from polygon: 0.2397 ha) · 1531.0 m from the MOIL working
- Team values: score 0.9369637966156006, uncertainty 0.03322857990860939, geologic setting 0.9527838408117297, surface analogue 0.9211437385796497, priority medium
- Composite 0.9188; contributions: prospectivity 0.3279, geologic_setting 0.1906, surface_analogue 0.1842, certainty 0.0967, brownfield_proximity 0.0694, evidence_completeness 0.0500
- Monte-Carlo rank: median 6.0, 5–95 % 4–8, top-5 in 35% of draws

**Geological explanation (Agent 2).** TGT_006 is #6 of 15 by prospectivity score (0.9370, relative percentile). Supporting evidence: strongest support is structural (ene_lineament_density, SHAP +2.853); geologic-setting score 0.953 is at or above the portfolio median (0.933). Cautions: largest negative contribution: sar_texture (SHAP -0.918, sar); very small footprint (0.24 ha ≈ 6 pixels of 20 m). These are satellite-proxy indicators, not mineral identification or assays.

| SHAP feature | Modality | Contribution |
|---|---|---|
| ene_lineament_density | structure | +2.8528 |
| lineament_density | structure | +1.4273 |
| vh_vv_db | sar | +0.2800 |
| roughness_m | terrain | +0.2744 |
| clay_hydroxyl | optical | +0.1468 |
| sar_texture | sar | -0.9177 |
| vh_db | sar | -0.5379 |
| B11 | optical | -0.3205 |

**Recommendation (Agent 6).** Geochemical Sampling for TGT_006. Reconnaissance soil geochemistry along traverses crossing the target. Additional: VERIFY_NOT_NOISE.
**Resource (Agent 3):** grade/tonnage UNAVAILABLE. **Production risk (Agent 4):** NOT APPLICABLE. **Review status:** PENDING_HUMAN_REVIEW; drilling authorised: False.

## 7. TGT_007

- Centroid 21.875101 N, 80.250337 E · area 0.6 ha (recomputed from polygon: 0.5993 ha) · 2213.9 m from the MOIL working
- Team values: score 0.9360789656639099, uncertainty 0.040283266454935074, geologic setting 0.9334786104998984, surface analogue 0.9386794073838425, priority medium
- Composite 0.9038; contributions: prospectivity 0.3276, geologic_setting 0.1867, surface_analogue 0.1877, certainty 0.0960, brownfield_proximity 0.0557, evidence_completeness 0.0500
- Monte-Carlo rank: median 7.0, 5–95 % 5–10, top-5 in 7% of draws

**Geological explanation (Agent 2).** TGT_007 is #7 of 15 by prospectivity score (0.9361, relative percentile). Supporting evidence: strongest support is structural (ene_lineament_density, SHAP +2.644); geologic-setting score 0.933 is at or above the portfolio median (0.933). Cautions: largest negative contribution: tpi_m (SHAP -0.511, terrain); very small footprint (0.6 ha ≈ 15 pixels of 20 m). These are satellite-proxy indicators, not mineral identification or assays.

| SHAP feature | Modality | Contribution |
|---|---|---|
| ene_lineament_density | structure | +2.6444 |
| lineament_density | structure | +1.8819 |
| sar_texture | sar | +0.4198 |
| B08 | optical | +0.4073 |
| slope_deg | terrain | +0.1277 |
| tpi_m | terrain | -0.5114 |
| B02 | optical | -0.4963 |
| bsi | optical | -0.1727 |

**Recommendation (Agent 6).** Geochemical Sampling for TGT_007. Reconnaissance soil geochemistry along traverses crossing the target. Additional: VERIFY_NOT_NOISE.
**Resource (Agent 3):** grade/tonnage UNAVAILABLE. **Production risk (Agent 4):** NOT APPLICABLE. **Review status:** PENDING_HUMAN_REVIEW; drilling authorised: False.

## 8. TGT_011

- Centroid 21.878525 N, 80.227490 E · area 0.6 ha (recomputed from polygon: 0.5993 ha) · 2660.0 m from the MOIL working
- Team values: score 0.9326168298721313, uncertainty 0.03707396984100342, geologic setting 0.9213259339772423, surface analogue 0.9439075198312759, priority low
- Composite 0.8926; contributions: prospectivity 0.3264, geologic_setting 0.1843, surface_analogue 0.1888, certainty 0.0963, brownfield_proximity 0.0468, evidence_completeness 0.0500
- Monte-Carlo rank: median 8.0, 5–95 % 6–11, top-5 in 1% of draws

**Geological explanation (Agent 2).** TGT_011 is #11 of 15 by prospectivity score (0.9326, relative percentile). Supporting evidence: strongest support is structural (ene_lineament_density, SHAP +1.571); surface-analogue score 0.944 is at or above the portfolio median (0.944). Cautions: largest negative contribution: tpi_m (SHAP -0.404, terrain); very small footprint (0.6 ha ≈ 15 pixels of 20 m). These are satellite-proxy indicators, not mineral identification or assays.

| SHAP feature | Modality | Contribution |
|---|---|---|
| ene_lineament_density | structure | +1.5710 |
| sar_texture | sar | +0.6917 |
| lineament_density | structure | +0.2470 |
| roughness_m | terrain | +0.2116 |
| B03 | optical | +0.1392 |
| tpi_m | terrain | -0.4038 |
| vh_db | sar | -0.1611 |
| ferric_iron | optical | -0.1603 |

**Recommendation (Agent 6).** Geochemical Sampling for TGT_011. Reconnaissance soil geochemistry along traverses crossing the target. Additional: VERIFY_NOT_NOISE.
**Resource (Agent 3):** grade/tonnage UNAVAILABLE. **Production risk (Agent 4):** NOT APPLICABLE. **Review status:** PENDING_HUMAN_REVIEW; drilling authorised: False.

## 9. TGT_012

- Centroid 21.857964 N, 80.272159 E · area 1.0 ha (recomputed from polygon: 0.9988 ha) · 2820.6 m from the MOIL working
- Team values: score 0.9316898584365845, uncertainty 0.054882559925317764, geologic setting 0.8862603972440932, surface analogue 0.9771192233032587, priority low
- Composite 0.8869; contributions: prospectivity 0.3261, geologic_setting 0.1773, surface_analogue 0.1954, certainty 0.0945, brownfield_proximity 0.0436, evidence_completeness 0.0500
- Monte-Carlo rank: median 9.0, 5–95 % 7–13, top-5 in 0% of draws

**Geological explanation (Agent 2).** TGT_012 is #12 of 15 by prospectivity score (0.9317, relative percentile). Supporting evidence: strongest support is structural (ene_lineament_density, SHAP +1.476); surface-analogue score 0.977 is at or above the portfolio median (0.944). Cautions: model uncertainty 0.055 is above the portfolio median (0.042); largest negative contribution: lineament_density (SHAP -2.279, structure); sub-scores disagree (setting 0.886 vs analogue 0.977). These are satellite-proxy indicators, not mineral identification or assays.

| SHAP feature | Modality | Contribution |
|---|---|---|
| ene_lineament_density | structure | +1.4764 |
| B08 | optical | +1.4463 |
| ndvi | optical | +0.5490 |
| B11 | optical | +0.4820 |
| sar_texture | sar | +0.4120 |
| lineament_density | structure | -2.2791 |
| bsi | optical | -0.1562 |
| ferric_iron | optical | -0.1363 |

**Recommendation (Agent 6).** Geochemical Sampling for TGT_012. Reconnaissance soil geochemistry along traverses crossing the target. Additional: MODEL_REVALIDATION.
**Resource (Agent 3):** grade/tonnage UNAVAILABLE. **Production risk (Agent 4):** NOT APPLICABLE. **Review status:** PENDING_HUMAN_REVIEW; drilling authorised: False.

## 10. TGT_005

- Centroid 21.823518 N, 80.266724 E · area 8.44 ha (recomputed from polygon: 8.43 ha) · 3579.9 m from the MOIL working
- Team values: score 0.9387097358703613, uncertainty 0.04218173027038574, geologic setting 0.9487518409847621, surface analogue 0.928667561543814, priority medium
- Composite 0.8782; contributions: prospectivity 0.3285, geologic_setting 0.1898, surface_analogue 0.1857, certainty 0.0958, brownfield_proximity 0.0284, evidence_completeness 0.0500
- Monte-Carlo rank: median 10.0, 5–95 % 8–13, top-5 in 0% of draws

**Geological explanation (Agent 2).** TGT_005 is #5 of 15 by prospectivity score (0.9387, relative percentile). Supporting evidence: strongest support is structural (ene_lineament_density, SHAP +1.885); geologic-setting score 0.949 is at or above the portfolio median (0.933). Cautions: largest negative contribution: vh_vv_db (SHAP -0.228, sar). These are satellite-proxy indicators, not mineral identification or assays.

| SHAP feature | Modality | Contribution |
|---|---|---|
| ene_lineament_density | structure | +1.8852 |
| lineament_density | structure | +1.7891 |
| B08 | optical | +0.2221 |
| B02 | optical | +0.0842 |
| ndvi | optical | +0.0800 |
| vh_vv_db | sar | -0.2278 |
| bsi | optical | -0.1573 |
| vh_db | sar | -0.1387 |

**Recommendation (Agent 6).** Geochemical Sampling for TGT_005. Reconnaissance soil geochemistry along traverses crossing the target.
**Resource (Agent 3):** grade/tonnage UNAVAILABLE. **Production risk (Agent 4):** NOT APPLICABLE. **Review status:** PENDING_HUMAN_REVIEW; drilling authorised: False.

## 11. TGT_008

- Centroid 21.890523 N, 80.230161 E · area 2.44 ha (recomputed from polygon: 2.437 ha) · 3889.7 m from the MOIL working
- Team values: score 0.9351059198379517, uncertainty 0.051550380885601044, geologic setting 0.9730024425813745, surface analogue 0.8972095283610676, priority medium
- Composite 0.8684; contributions: prospectivity 0.3273, geologic_setting 0.1946, surface_analogue 0.1794, certainty 0.0948, brownfield_proximity 0.0222, evidence_completeness 0.0500
- Monte-Carlo rank: median 12.0, 5–95 % 8–15, top-5 in 0% of draws

**Geological explanation (Agent 2).** TGT_008 is #8 of 15 by prospectivity score (0.9351, relative percentile). Supporting evidence: strongest support is structural (lineament_density, SHAP +2.687); geologic-setting score 0.973 is at or above the portfolio median (0.933). Cautions: model uncertainty 0.052 is above the portfolio median (0.042); largest negative contribution: B02 (SHAP -0.828, optical); sub-scores disagree (setting 0.973 vs analogue 0.897). These are satellite-proxy indicators, not mineral identification or assays.

| SHAP feature | Modality | Contribution |
|---|---|---|
| lineament_density | structure | +2.6865 |
| ene_lineament_density | structure | +1.7647 |
| tpi_m | terrain | +0.5627 |
| B11 | optical | +0.3375 |
| vh_vv_db | sar | +0.1464 |
| B02 | optical | -0.8277 |
| clay_hydroxyl | optical | -0.7237 |
| sar_texture | sar | -0.5897 |

**Recommendation (Agent 6).** Desk Review for TGT_008. Desk review against GSI maps and historic records before any field spend. Additional: MODEL_REVALIDATION.
**Resource (Agent 3):** grade/tonnage UNAVAILABLE. **Production risk (Agent 4):** NOT APPLICABLE. **Review status:** PENDING_HUMAN_REVIEW; drilling authorised: False.

## 12. TGT_013

- Centroid 21.819898 N, 80.201033 E · area 1.12 ha (recomputed from polygon: 1.1186 ha) · 3821.0 m from the MOIL working
- Team values: score 0.9311574697494507, uncertainty 0.049740154296159744, geologic setting 0.9151976941815495, surface analogue 0.9471172535360919, priority low
- Composite 0.8670; contributions: prospectivity 0.3259, geologic_setting 0.1830, surface_analogue 0.1894, certainty 0.0950, brownfield_proximity 0.0236, evidence_completeness 0.0500
- Monte-Carlo rank: median 12.0, 5–95 % 9–15, top-5 in 0% of draws

**Geological explanation (Agent 2).** TGT_013 is #13 of 15 by prospectivity score (0.9312, relative percentile). Supporting evidence: strongest support is structural (ene_lineament_density, SHAP +2.781); surface-analogue score 0.947 is at or above the portfolio median (0.944). Cautions: model uncertainty 0.050 is above the portfolio median (0.042); largest negative contribution: oxide_dark_index (SHAP -0.362, optical). These are satellite-proxy indicators, not mineral identification or assays.

| SHAP feature | Modality | Contribution |
|---|---|---|
| ene_lineament_density | structure | +2.7810 |
| lineament_density | structure | +1.5901 |
| sar_texture | sar | +0.7179 |
| ndvi | optical | +0.1187 |
| B02 | optical | +0.0889 |
| oxide_dark_index | optical | -0.3624 |
| tpi_m | terrain | -0.3533 |
| vh_db | sar | -0.3485 |

**Recommendation (Agent 6).** Desk Review for TGT_013. Desk review against GSI maps and historic records before any field spend. Additional: MODEL_REVALIDATION.
**Resource (Agent 3):** grade/tonnage UNAVAILABLE. **Production risk (Agent 4):** NOT APPLICABLE. **Review status:** PENDING_HUMAN_REVIEW; drilling authorised: False.

## 13. TGT_014

- Centroid 21.819468 N, 80.198866 E · area 0.4 ha (recomputed from polygon: 0.3995 ha) · 4073.0 m from the MOIL working
- Team values: score 0.9307827949523926, uncertainty 0.04204724356532097, geologic setting 0.9167609554359639, surface analogue 0.9448046917573176, priority low
- Composite 0.8624; contributions: prospectivity 0.3258, geologic_setting 0.1834, surface_analogue 0.1890, certainty 0.0958, brownfield_proximity 0.0185, evidence_completeness 0.0500
- Monte-Carlo rank: median 12.0, 5–95 % 9–15, top-5 in 0% of draws

**Geological explanation (Agent 2).** TGT_014 is #14 of 15 by prospectivity score (0.9308, relative percentile). Supporting evidence: strongest support is structural (ene_lineament_density, SHAP +2.652); surface-analogue score 0.945 is at or above the portfolio median (0.944). Cautions: largest negative contribution: vh_db (SHAP -0.420, sar); very small footprint (0.4 ha ≈ 10 pixels of 20 m). These are satellite-proxy indicators, not mineral identification or assays.

| SHAP feature | Modality | Contribution |
|---|---|---|
| ene_lineament_density | structure | +2.6524 |
| sar_texture | sar | +0.7415 |
| slope_deg | terrain | +0.3319 |
| roughness_m | terrain | +0.2998 |
| B02 | optical | +0.1576 |
| vh_db | sar | -0.4203 |
| tpi_m | terrain | -0.4066 |
| oxide_dark_index | optical | -0.2115 |

**Recommendation (Agent 6).** Desk Review for TGT_014. Desk review against GSI maps and historic records before any field spend. Additional: VERIFY_NOT_NOISE.
**Resource (Agent 3):** grade/tonnage UNAVAILABLE. **Production risk (Agent 4):** NOT APPLICABLE. **Review status:** PENDING_HUMAN_REVIEW; drilling authorised: False.

## 14. TGT_004

- Centroid 21.854682 N, 80.176540 E · area 0.24 ha (recomputed from polygon: 0.2397 ha) · 4969.1 m from the MOIL working
- Team values: score 0.9389491081237793, uncertainty 0.03646314516663551, geologic setting 0.9470028483986225, surface analogue 0.9308953554705258, priority medium
- Composite 0.8512; contributions: prospectivity 0.3286, geologic_setting 0.1894, surface_analogue 0.1862, certainty 0.0964, brownfield_proximity 0.0006, evidence_completeness 0.0500
- Monte-Carlo rank: median 14.0, 5–95 % 11–15, top-5 in 0% of draws

**Geological explanation (Agent 2).** TGT_004 is #4 of 15 by prospectivity score (0.9389, relative percentile). Supporting evidence: strongest support is structural (lineament_density, SHAP +2.656); geologic-setting score 0.947 is at or above the portfolio median (0.933). Cautions: largest negative contribution: clay_hydroxyl (SHAP -0.745, optical); very small footprint (0.24 ha ≈ 6 pixels of 20 m). These are satellite-proxy indicators, not mineral identification or assays.

| SHAP feature | Modality | Contribution |
|---|---|---|
| lineament_density | structure | +2.6562 |
| ene_lineament_density | structure | +1.7992 |
| B11 | optical | +0.4814 |
| sar_texture | sar | +0.3443 |
| vh_vv_db | sar | +0.1532 |
| clay_hydroxyl | optical | -0.7452 |
| vh_db | sar | -0.4722 |
| B02 | optical | -0.4660 |

**Recommendation (Agent 6).** Desk Review for TGT_004. Desk review against GSI maps and historic records before any field spend. Additional: VERIFY_NOT_NOISE.
**Resource (Agent 3):** grade/tonnage UNAVAILABLE. **Production risk (Agent 4):** NOT APPLICABLE. **Review status:** PENDING_HUMAN_REVIEW; drilling authorised: False.

## 15. TGT_015

- Centroid 21.857238 N, 80.177404 E · area 4.44 ha (recomputed from polygon: 4.4345 ha) · 4782.2 m from the MOIL working
- Team values: score 0.9299992918968201, uncertainty 0.0362364836037159, geologic setting 0.9283396410381377, surface analogue 0.9316589859390951, priority low
- Composite 0.8482; contributions: prospectivity 0.3255, geologic_setting 0.1857, surface_analogue 0.1863, certainty 0.0964, brownfield_proximity 0.0044, evidence_completeness 0.0500
- Monte-Carlo rank: median 14.0, 5–95 % 11–15, top-5 in 0% of draws

**Geological explanation (Agent 2).** TGT_015 is #15 of 15 by prospectivity score (0.9300, relative percentile). Supporting evidence: strongest support is structural (lineament_density, SHAP +1.851). Cautions: largest negative contribution: B02 (SHAP -0.735, optical). These are satellite-proxy indicators, not mineral identification or assays.

| SHAP feature | Modality | Contribution |
|---|---|---|
| lineament_density | structure | +1.8505 |
| ene_lineament_density | structure | +1.8278 |
| B08 | optical | +0.2651 |
| B11 | optical | +0.2438 |
| vh_vv_db | sar | +0.1293 |
| B02 | optical | -0.7346 |
| tpi_m | terrain | -0.5467 |
| clay_hydroxyl | optical | -0.5094 |

**Recommendation (Agent 6).** Desk Review for TGT_015. Desk review against GSI maps and historic records before any field spend.
**Resource (Agent 3):** grade/tonnage UNAVAILABLE. **Production risk (Agent 4):** NOT APPLICABLE. **Review status:** PENDING_HUMAN_REVIEW; drilling authorised: False.
