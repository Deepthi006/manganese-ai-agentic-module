"""
run_real_bharveli.py — run the six agents in REAL_BHARVELI mode + the real-mode Decision Engine.

    python run_real_bharveli.py                      # baseline weights, saves reports
    python run_real_bharveli.py --scenario geology_focus
    python run_real_bharveli.py --no-save

Reads incoming_team_data/ read-only. Writes outputs/real_bharveli/:
  real_orchestration_report_<run>.json, real_decision_report_<run>_<scenario>.json,
  real_ranked_targets_<run>_<scenario>.csv, real_analysis_report_<run>.md
"""

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from decision_engine.real_mode import SCENARIOS  # noqa: E402
from dashboard.services.real_service import run_real_analysis  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--scenario", choices=list(SCENARIOS), default="baseline")
    ap.add_argument("--no-save", action="store_true")
    args = ap.parse_args()
    b = run_real_analysis(scenario=args.scenario, save=not args.no_save)
    pr = b.pipeline_result or {}
    print(f"Run {b.run_id}: orchestration {pr.get('status')}")
    for k, s in (pr.get("pipeline_steps") or {}).items():
        print(f"  {k:22} {s['status']:8} {s['duration_s']:.4f}s  attempts={s.get('attempts')}")
    for e in b.errors:
        print("  ERROR:", e)
    if b.decision_report:
        print("Top 5 (composite, median Monte-Carlo rank):")
        for t in b.decision_report["ranked_targets"][:5]:
            print(f"  {t['rank']}. {t['target_id']}  {t['composite_score']:.4f}  {t['decision_tier']}  "
                  f"median rank {t['rank_stability']['median_rank']}  -> {t['recommended_action']}")
        print("Human review: mandatory for all targets. Drilling authorised: never.")
    for k, p in b.report_paths.items():
        print(f"  saved {k}: {p}")
    return 0 if b.ok else 1


if __name__ == "__main__":
    sys.exit(main())
