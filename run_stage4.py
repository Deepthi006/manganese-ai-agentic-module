"""
run_stage4.py
==============
Stage 4 — Quick runner script.

Usage (from project root):
    python run_stage4.py
    python run_stage4.py --dataset data/simulated/manganese_simulated_dataset.csv
"""
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from engine.orchestrator import ManganeseOrchestrator, save_report, print_pipeline_summary

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default=None)
    parser.add_argument("--no-report", action="store_true")
    args = parser.parse_args()

    orch   = ManganeseOrchestrator(dataset_path=args.dataset)
    result = orch.run()
    print_pipeline_summary(result)

    if not args.no_report:
        path = save_report(result, result["run_id"])
        print(f"\nFull JSON report saved → {path}")
