from __future__ import annotations

import argparse
import time
from pathlib import Path

from cchp_pymoo.runtime import configure_single_threaded_numerics

configure_single_threaded_numerics()


PRESETS = {
    "test": {"pop_size": 10, "n_gen": 5, "methods": ["std", "euclidean"]},
    "quick": {"pop_size": 20, "n_gen": 20, "methods": ["std", "euclidean", "economic_only"]},
    "full": {"pop_size": 80, "n_gen": 150, "methods": ["std", "euclidean", "pearson", "ssr", "economic_only"]},
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Python 3.11 geatpy CCHP migration runner")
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

    from case_config import get_case
    from cchp_pymoo.geatpy_backend import run_geatpy_method
    from cchp_pymoo.results import export_experiment
    from cchp_pymoo.solver import preferred_solver_names

    preset = PRESETS.get(args.mode, PRESETS["test"])
    case_config = get_case(args.case)
    active_methods = args.methods or list(preset["methods"])
    active_pop_size = args.pop_size or int(preset["pop_size"])
    active_n_gen = args.n_gen or int(preset["n_gen"])
    solver_names = preferred_solver_names(args.solver)
    output_dir = Path(args.output) if args.output else _default_output_dir(args.case)

    results = {}
    for method in active_methods:
        result = run_geatpy_method(
            method=method,
            case_config=case_config,
            solver_names=solver_names,
            pop_size=active_pop_size,
            n_gen=active_n_gen,
            seed=args.seed,
            workers=args.workers,
            max_typical_days=args.max_typical_days,
        )
        results[method] = result
        print(f"Method {method} completed: {result.runtime_seconds:.2f}s")
        export_experiment(
            output_dir=output_dir,
            case_name=args.case,
            methods=active_methods,
            solver_names=solver_names,
            seed=args.seed,
            pop_size=active_pop_size,
            n_gen=active_n_gen,
            results=results,
            backend="geatpy",
            case_config=case_config,
        )

    print(f"Result directory: {output_dir}")
    return 0


def _default_output_dir(case_name: str) -> Path:
    stamp = time.strftime("%Y%m%d_%H%M%S")
    return Path("Results_py311") / f"CCHP_geatpy_{case_name}_{stamp}"


if __name__ == "__main__":
    raise SystemExit(main())
