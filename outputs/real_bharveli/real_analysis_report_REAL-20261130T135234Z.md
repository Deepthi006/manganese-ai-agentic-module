# Real Bharveli Exploration — Agent Analysis Report

_Run `REAL-20261130T135234Z` · generated 2026-11-30T13:52:34.433454+00:00 · scenario `baseline`_

> **REAL BHARVELI DATA.** Scores are relative, uncalibrated prospectivity percentiles from the team satellite model — not probabilities of manganese. Targets are hypotheses, not reserves. No grade, tonnage or reserve is estimated. Every target requires human geological review; no drilling is authorised.

## 1. Data and provenance

- Source: `incoming_team_data/processed/vectors/prospectivity_targets.geojson` (read-only), SHA-256 `607f4b87394d4cbf261af4b736abb8cbbc0ec0775455c571453d48ea409bcedb`
- Study area `BHARWELI_PILOT_01`, model `d2-pu-ensemble-v2-no-abs-elevation`, data `d1-real-v1.0.0`
- Targets valid / excluded: 15 / 0
- Team model confidence: low (spatial validation weak)

## 2. Agent execution

| Step | Agent | Status | Duration (s) | Attempts | Dependencies met |
|---|---|---|---|---|---|
| step1_validation | Data Validation Agent | SUCCESS | 0.0003 | 1 | True |
| step2_resource | Resource Assessment Agent | PARTIAL | 0.0001 | 1 | True |
| step2_risk | Production Risk Assessment Agent | PARTIAL | 0.0002 | 1 | True |
| step2_geological | Geological Analysis Agent | SUCCESS | 0.0078 | 1 | True |
| step3_decision | Exploration Decision Agent | SUCCESS | 0.0003 | 1 | True |
| step4_recommendation | Recommendation and Explanation Agent | SUCCESS | 0.0002 | 1 | True |

Overall orchestration status: **PARTIAL** (PARTIAL = some evidence is unavailable, reported honestly by the Resource and Production Risk agents).

## 3. Data validation (Agent 1)

- Quality score: **90.0** / 100 — method: 100 − 5×ERRORs(cap 40) − 0.5×WARNINGs(cap 20) − 10×failed team QC − 10×(1 − completeness) − 2×range violations − 2×logic violations
- Team QC: PASS_WITH_GAPS; failed: ['geology_vectors_present']
- Field completeness (%): {'score': 100.0, 'uncertainty': 100.0, 'area_ha': 100.0, 'dist_to_known_working_m': 100.0, 'surface_analogue_score': 100.0, 'geologic_setting_score': 100.0, 'shap_drivers': 100.0}

| Evidence | Status |
|---|---|
| prospectivity_score | AVAILABLE |
| model_uncertainty | AVAILABLE |
| geologic_setting_score | AVAILABLE |
| surface_analogue_score | AVAILABLE |
| shap_feature_contributions | AVAILABLE |
| target_polygons | AVAILABLE |
| distance_to_known_working | AVAILABLE |
| manganese_grade_pct | UNAVAILABLE |
| estimated_tonnage_Mt | UNAVAILABLE |
| resource_category | UNAVAILABLE |
| depth_to_ore_m | UNAVAILABLE |
| magnetic_intensity_nT | UNAVAILABLE |
| iron_content_pct | UNAVAILABLE |
| target_level_production_or_demand | UNAVAILABLE |
| geology_vectors | UNAVAILABLE |

## 4. Geological analysis (Agent 2)

15 real Bharveli targets analysed. Prospectivity scores span 0.9300–0.9420 (narrow; all are high relative percentiles of the study area). Across the reported SHAP drivers the dominant evidence modality is 'structure' (62% of |SHAP|); the most frequent driver is ene_lineament_density. Geology vectors are unavailable, so structure is inferred from DEM lineaments only.

Modality share of |SHAP|: {'structure': 0.6212, 'optical': 0.1834, 'sar': 0.1266, 'terrain': 0.0688}

_SHAP values are additive contributions in the team model's output units. They are NOT probabilities or percentages. Only each target's top 5 positive and top 3 negative drivers are stored in the source, so importance is computed over reported drivers only._

| Feature | Modality | Mean |SHAP| | Targets | +/− |
|---|---|---|---|---|
| ene_lineament_density | structure | 2.0082 | 15 | 15/0 |
| lineament_density | structure | 1.8216 | 14 | 13/1 |
| sar_texture | sar | 0.5241 | 12 | 10/2 |
| tpi_m | terrain | 0.4915 | 10 | 2/8 |
| B08 | optical | 0.6019 | 8 | 5/3 |
| vh_db | sar | 0.3739 | 11 | 4/7 |
| B11 | optical | 0.327 | 9 | 5/4 |
| B02 | optical | 0.4079 | 7 | 3/4 |
| clay_hydroxyl | optical | 0.4486 | 6 | 2/4 |
| ndvi | optical | 0.1861 | 6 | 4/2 |

## 5. Resource assessment (Agent 3)

Status: **NOT_ESTIMABLE_FROM_AVAILABLE_DATA** — No grade, tonnage or reserve is estimated for the Bharveli targets. Prospectivity is not a resource.

## 6. Production risk (Agent 4)

Target-level production risk: **NOT APPLICABLE** (undeveloped targets). Simulated production data not used.

Official national supply context: In FY 2022-23 imports supplied 62% of India's apparent manganese-ore supply (official data). This motivates domestic exploration but says nothing about any individual target's future production.

## 7. Decision Engine ranking (Agent 5 + real-mode Decision Engine)

Weights: {'prospectivity': 0.35, 'geologic_setting': 0.2, 'surface_analogue': 0.2, 'certainty': 0.1, 'brownfield_proximity': 0.1, 'evidence_completeness': 0.05}

Uncertainty: Monte-Carlo re-ranking, prospectivity ~ Normal(score, uncertainty), 2000 draws, seed 20261130

| Rank | Target | Tier | Composite | Prospectivity | Uncertainty | MC rank 5–95 % | Top-5 freq. | Distance (m) | Action |
|---|---|---|---|---|---|---|---|---|---|
| 1 | TGT_001 | TIER_1_FOLLOW_UP | 0.9479 | 0.9420 | 0.0363 | 1–5 | 0.98 | 251 | FIELD_VERIFICATION_AND_MAPPING |
| 2 | TGT_002 | TIER_1_FOLLOW_UP | 0.9463 | 0.9417 | 0.0494 | 1–6 | 0.95 | 251 | FIELD_VERIFICATION_AND_MAPPING |
| 3 | TGT_003 | TIER_1_FOLLOW_UP | 0.9454 | 0.9401 | 0.0462 | 1–6 | 0.94 | 251 | FIELD_VERIFICATION_AND_MAPPING |
| 4 | TGT_009 | TIER_1_FOLLOW_UP | 0.9414 | 0.9348 | 0.0468 | 1–6 | 0.91 | 251 | FIELD_VERIFICATION_AND_MAPPING |
| 5 | TGT_010 | TIER_1_FOLLOW_UP | 0.9383 | 0.9329 | 0.0641 | 1–7 | 0.79 | 251 | FIELD_VERIFICATION_AND_MAPPING |
| 6 | TGT_006 | TIER_2_FOLLOW_UP | 0.9188 | 0.9370 | 0.0332 | 4–8 | 0.35 | 1531 | GEOCHEMICAL_SAMPLING |
| 7 | TGT_007 | TIER_2_FOLLOW_UP | 0.9038 | 0.9361 | 0.0403 | 5–10 | 0.07 | 2214 | GEOCHEMICAL_SAMPLING |
| 8 | TGT_011 | TIER_2_FOLLOW_UP | 0.8926 | 0.9326 | 0.0371 | 6–11 | 0.01 | 2660 | GEOCHEMICAL_SAMPLING |
| 9 | TGT_012 | TIER_2_FOLLOW_UP | 0.8869 | 0.9317 | 0.0549 | 7–13 | 0.00 | 2821 | GEOCHEMICAL_SAMPLING |
| 10 | TGT_005 | TIER_2_FOLLOW_UP | 0.8782 | 0.9387 | 0.0422 | 8–13 | 0.00 | 3580 | GEOCHEMICAL_SAMPLING |
| 11 | TGT_008 | TIER_3_LOW_RELATIVE_EVIDENCE | 0.8684 | 0.9351 | 0.0516 | 8–15 | 0.00 | 3890 | DESK_REVIEW |
| 12 | TGT_013 | TIER_3_LOW_RELATIVE_EVIDENCE | 0.8670 | 0.9312 | 0.0497 | 9–15 | 0.00 | 3821 | DESK_REVIEW |
| 13 | TGT_014 | TIER_3_LOW_RELATIVE_EVIDENCE | 0.8624 | 0.9308 | 0.0420 | 9–15 | 0.00 | 4073 | DESK_REVIEW |
| 14 | TGT_004 | TIER_3_LOW_RELATIVE_EVIDENCE | 0.8512 | 0.9389 | 0.0365 | 11–15 | 0.00 | 4969 | DESK_REVIEW |
| 15 | TGT_015 | TIER_3_LOW_RELATIVE_EVIDENCE | 0.8482 | 0.9300 | 0.0362 | 11–15 | 0.00 | 4782 | DESK_REVIEW |

Weight sensitivity (±20 % per criterion): minimum Spearman vs baseline 0.9929; top-1 changes in 0 of 12 perturbations.

**Interpretation note:** the team prospectivity scores are nearly equal (narrow range), so the composite ranking is separated mainly by distance to the known MOIL working (brownfield proximity) and by the two sub-scores. This is a deliberate, documented brownfield preference — change the weights to test it.

## 8. Recommendations (Agent 6)

15 real Bharveli targets were validated (quality score 90.0), analysed and ranked on supported evidence. Highest composite: TGT_001 (0.9479); recommended next step: field verification and mapping. No grade, tonnage or reserve is estimated (no drilling/assay data). In FY 2022-23 imports supplied 62% of India's apparent manganese-ore supply (official data). This motivates domestic exploration but says nothing about any individual target's future production. All recommendations require human geological review; no drilling is authorised.

### TGT_001 — FIELD_VERIFICATION_AND_MAPPING

Field Verification And Mapping for TGT_001. Field visit with outcrop mapping and rock-chip sampling to test the surface signal.

- Composite decision score 0.9479 (rank 1 of 15).
- Prospectivity score 0.9420 — relative percentile, not a probability.
- Geologic setting 0.9341; surface analogue 0.9500.
- Model uncertainty ±0.0363.
- Area 7.0 ha; 251 m from the known MOIL working.
- Top SHAP contributions: lineament_density (+1.916), ene_lineament_density (+1.878), sar_texture (+0.500).
- Cautions: largest negative contribution: tpi_m (SHAP -0.436, terrain)

### TGT_002 — FIELD_VERIFICATION_AND_MAPPING

Field Verification And Mapping for TGT_002. Field visit with outcrop mapping and rock-chip sampling to test the surface signal.

- Composite decision score 0.9463 (rank 2 of 15).
- Prospectivity score 0.9417 — relative percentile, not a probability.
- Geologic setting 0.9579; surface analogue 0.9254.
- Model uncertainty ±0.0494.
- Area 46.96 ha; 251 m from the known MOIL working.
- Top SHAP contributions: lineament_density (+2.131), ene_lineament_density (+1.762), vh_db (+0.233).
- Cautions: model uncertainty 0.049 is above the portfolio median (0.042); largest negative contribution: B08 (SHAP -0.830, optical)

### TGT_003 — FIELD_VERIFICATION_AND_MAPPING

Field Verification And Mapping for TGT_003. Field visit with outcrop mapping and rock-chip sampling to test the surface signal.

- Composite decision score 0.9454 (rank 3 of 15).
- Prospectivity score 0.9401 — relative percentile, not a probability.
- Geologic setting 0.9353; surface analogue 0.9448.
- Model uncertainty ±0.0462.
- Area 22.16 ha; 251 m from the known MOIL working.
- Top SHAP contributions: ene_lineament_density (+1.817), lineament_density (+1.066), vh_db (+1.015).
- Cautions: model uncertainty 0.046 is above the portfolio median (0.042); largest negative contribution: B08 (SHAP -0.719, optical)

### TGT_009 — FIELD_VERIFICATION_AND_MAPPING

Field Verification And Mapping for TGT_009. Field visit with outcrop mapping and rock-chip sampling to test the surface signal.

- Composite decision score 0.9414 (rank 4 of 15).
- Prospectivity score 0.9348 — relative percentile, not a probability.
- Geologic setting 0.9205; surface analogue 0.9491.
- Model uncertainty ±0.0468.
- Area 22.0 ha; 251 m from the known MOIL working.
- Top SHAP contributions: lineament_density (+2.098), ene_lineament_density (+1.593), B08 (+0.269).
- Cautions: model uncertainty 0.047 is above the portfolio median (0.042); largest negative contribution: tpi_m (SHAP -0.421, terrain)

### TGT_010 — FIELD_VERIFICATION_AND_MAPPING (+ MODEL_REVALIDATION)

Field Verification And Mapping for TGT_010. Field visit with outcrop mapping and rock-chip sampling to test the surface signal.

- Composite decision score 0.9383 (rank 5 of 15).
- Prospectivity score 0.9329 — relative percentile, not a probability.
- Geologic setting 0.9185; surface analogue 0.9474.
- Model uncertainty ±0.0641.
- Area 2.68 ha; 251 m from the known MOIL working.
- Top SHAP contributions: lineament_density (+1.883), ene_lineament_density (+1.818), sar_texture (+0.467).
- Cautions: model uncertainty 0.064 is above the portfolio median (0.042); largest negative contribution: tpi_m (SHAP -1.081, terrain)

## 9. Limitations

- Prospectivity scores are relative, uncalibrated percentiles — not probabilities of manganese.
- Targets are hypotheses, not confirmed reserves or resources.
- Team model confidence is low (weak spatial validation).
- Structural evidence is DEM-derived; spectral evidence is broadband proxy only.

## 10. Safety

Decision support only. Every target requires human geological review. Prospectivity is not a probability of manganese, targets are not reserves, and no drilling is authorised by this system.
