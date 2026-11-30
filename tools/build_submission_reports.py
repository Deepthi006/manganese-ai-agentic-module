"""
tools/build_submission_reports.py
==================================
Regenerates the submission reports from ACTUAL agent / engine outputs (nothing hand-written):

  docs/final_documentation/reports/REAL_DATA_DEMONSTRATION_REPORT.md   (six agents + real Decision Engine)
  docs/final_documentation/reports/BHARVELI_TARGET_ANALYSIS_REPORT.md   (all 15 targets in detail)
  docs/final_documentation/reports/SYNTHETIC_DATA_VALIDATION_REPORT.md  (Stage 2 validation)

    python tools/build_submission_reports.py
"""

import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dashboard.services.real_service import build_markdown_report, run_real_analysis  # noqa: E402
from generative_ai import validation_report  # noqa: E402

OUT = ROOT / "docs" / "final_documentation" / "reports"


def target_report(b) -> str:
    de, val = b.decision_report, b.outputs("step1_validation")
    geo = {g["target_id"]: g for g in b.outputs("step2_geological")["target_analyses"]}
    rec = {r["target_id"]: r for r in b.outputs("step4_recommendation")["target_recommendations"]}
    src = {t["target_id"]: t for t in val["validated_targets"]}
    L = ["# Bharveli Target Analysis Report (all 15 real targets)", "",
         f"_Agent run `{b.run_id}` · Decision Engine scenario `{de['scenario']}` · generated {de['generated_at']}_", "",
         "> **REAL BHARVELI DATA** from the team satellite prospectivity model. Scores are relative, uncalibrated "
         "percentiles — not probabilities of manganese. Targets are hypotheses, not reserves. SHAP values are "
         "contributions in model output units, not percentages. Human review is mandatory; no drilling is authorised.", "",
         "| Rank | Target | Centroid (lat, lon) | Area (ha) | Prospectivity | Uncertainty | Composite | MC rank 5–95 % | Tier | Action |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for t in de["ranked_targets"]:
        s, m = src[t["target_id"]], t["rank_stability"]
        L.append(f"| {t['rank']} | {t['target_id']} | {s['centroid_lat']:.5f}, {s['centroid_lon']:.5f} | {s['area_ha']} | "
                 f"{s['score']:.4f} | {s['uncertainty']:.4f} | {t['composite_score']:.4f} | {m['rank_p05']}–{m['rank_p95']} | "
                 f"{t['decision_tier']} | {t['recommended_action']} |")
    for t in de["ranked_targets"]:
        tid, s, g, r = t["target_id"], src[t["target_id"]], geo[t["target_id"]], rec[t["target_id"]]
        L += ["", f"## {t['rank']}. {tid}", "",
              f"- Centroid {s['centroid_lat']:.6f} N, {s['centroid_lon']:.6f} E · area {s['area_ha']} ha "
              f"(recomputed from polygon: {s['geometry_area_ha']} ha) · {s['dist_to_known_working_m']:.1f} m from the MOIL working",
              f"- Team values: score {s['score']!r}, uncertainty {s['uncertainty']!r}, geologic setting "
              f"{s['geologic_setting_score']!r}, surface analogue {s['surface_analogue_score']!r}, priority {s['priority']}",
              f"- Composite {t['composite_score']:.4f}; contributions: "
              + ", ".join(f"{k} {v:.4f}" for k, v in t["contributions"].items()),
              f"- Monte-Carlo rank: median {t['rank_stability']['median_rank']}, 5–95 % {t['rank_stability']['rank_p05']}–"
              f"{t['rank_stability']['rank_p95']}, top-5 in {t['rank_stability']['top5_frequency']:.0%} of draws",
              "", f"**Geological explanation (Agent 2).** {g['explanation']}", "",
              "| SHAP feature | Modality | Contribution |", "|---|---|---|",
              *[f"| {d['feature']} | {d['modality']} | {d['shap']:+.4f} |" for d in s["shap_drivers"]],
              "", f"**Recommendation (Agent 6).** {r['recommendation']}"
              + (f" Additional: {', '.join(r['additional_actions'])}." if r["additional_actions"] else ""),
              f"**Resource (Agent 3):** grade/tonnage UNAVAILABLE. **Production risk (Agent 4):** NOT APPLICABLE. "
              f"**Review status:** {t['review_status']}; drilling authorised: {t['drilling_authorised']}."]
    return "\n".join(L) + "\n"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    b = run_real_analysis(save=True)
    if not b.ok:
        raise SystemExit(f"Real analysis failed: {b.errors}")
    (OUT / "REAL_DATA_DEMONSTRATION_REPORT.md").write_text(build_markdown_report(b), encoding="utf-8")
    (OUT / "BHARVELI_TARGET_ANALYSIS_REPORT.md").write_text(target_report(b), encoding="utf-8")
    validation_report.main()
    shutil.copyfile(validation_report.OUT_DIR / "synthetic_validation_report.md", OUT / "SYNTHETIC_DATA_VALIDATION_REPORT.md")
    print("Reports written to", OUT, "| run", b.run_id)


if __name__ == "__main__":
    main()
