from __future__ import annotations

import argparse

from cchp_pymoo.runtime import configure_single_threaded_numerics

configure_single_threaded_numerics()

from cchp_pymoo.experiment import PRESETS, run_experiment


def main() -> int:
    parser = argparse.ArgumentParser(description="Python 3.11 pymoo CCHP migration runner")
    parser.add_argument("--case", choices=["german", "songshan_lake"], default="german")
    parser.add_argument("--mode", choices=["test", "quick", "full", "custom"], default="test")
    parser.add_argument("--methods", nargs="+", choices=["std", "euclidean", "pearson", "ssr", "economic_only"])
    parser.add_argument("--solver", choices=["gurobi_direct", "highs"], default=None)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--seed", type=int, default=20260618)
    parser.add_argument("--pop-size", type=int, default=None)
    parser.add_argument("--n-gen", type=int, default=None)
    parser.add_argument("--max-typical-days", type=int, default=None)
    parser.add_argument("--output", default=None)
    args = parser.parse_args()

    preset = PRESETS.get(args.mode, {})
    run_experiment(
        case_name=args.case,
        mode=args.mode,
        methods=args.methods,
        solver=args.solver,
        pop_size=args.pop_size or preset.get("pop_size"),
        n_gen=args.n_gen or preset.get("n_gen"),
        seed=args.seed,
        workers=args.workers,
        output=args.output,
        max_typical_days=args.max_typical_days,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
