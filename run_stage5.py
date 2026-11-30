"""
run_stage5.py
==============
Stage 5 — Decision Engine runner.

Usage (from project root):
    python run_stage5.py                                   # run Stage 4 live on the 500-row dataset
    python run_stage5.py --from-report outputs/reports/orchestration_report_<id>.json
    python run_stage5.py --scenario risk_averse
    python run_stage5.py --supply-effect neutral --no-save

Does not save a Stage 4 report (the orchestrator is only called, not modified).
"""
import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from decision_engine.config import SCENARIOS, SUPPLY_SHORTAGE_EFFECTS, get_config
from decision_engine.engine import DecisionEngine, print_decision_summary


def main() -> None:
    p = argparse.ArgumentParser(description="Stage 5 — Manganese Decision Engine")
    p.add_argument("--from-report", default=None, help="Saved Stage 4 orchestration report JSON")
    p.add_argument("--dataset", default=None, help="Dataset CSV (default: 500-row simulated dataset)")
    p.add_argument("--scenario", default="baseline", choices=sorted(SCENARIOS))
    p.add_argument("--supply-effect", default=None, choices=SUPPLY_SHORTAGE_EFFECTS)
    p.add_argument("--output-dir", default=None)
    p.add_argument("--no-save", action="store_true")
    args = p.parse_args()

    overrides = {"supply_shortage_effect": args.supply_effect} if args.supply_effect else {}
    cfg = get_config(args.scenario, **overrides)

    if args.from_report:
        engine = DecisionEngine.from_report_file(args.from_report, config=cfg, dataset_path=args.dataset)
    else:
        engine = DecisionEngine.from_orchestrator(dataset_path=args.dataset, config=cfg)

    report = engine.run()
    print_decision_summary(report)
    if not args.no_save:
        paths = DecisionEngine.save_report(report, args.output_dir)
        print(f"\nJSON report → {paths['json']}\nCSV targets → {paths['csv']}")


if __name__ == "__main__":
    main()
