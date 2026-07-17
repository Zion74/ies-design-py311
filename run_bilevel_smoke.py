from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from cchp_pymoo.experiment import run_experiment


PENALTY_OBJECTIVE = 1e10


def verify_smoke_output(output_dir: Path) -> dict:
    required_paths = {
        "objectives": output_dir / "Std" / "ObjV_Std.csv",
        "capacities": output_dir / "Std" / "Phen_Std.csv",
        "pareto": output_dir / "Std" / "Pareto_Std.csv",
        "metadata": output_dir / "run_metadata.json",
    }
    missing = [str(path) for path in required_paths.values() if not path.exists()]
    if missing:
        raise RuntimeError(f"Smoke output is incomplete: {missing}")

    objectives = np.loadtxt(
        required_paths["objectives"],
        delimiter=",",
        skiprows=1,
        ndmin=2,
    )
    if objectives.size == 0 or not np.isfinite(objectives).all():
        raise RuntimeError("Smoke output contains no finite objective values")
    if np.all(objectives[:, 0] >= PENALTY_OBJECTIVE):
        raise RuntimeError(
            "Every candidate received the lower-model penalty; the dispatch/solver path did not solve"
        )

    metadata = json.loads(required_paths["metadata"].read_text(encoding="utf-8"))
    return {
        "output_dir": str(output_dir),
        "solver_names": metadata.get("solver_names", []),
        "candidate_count": int(objectives.shape[0]),
        "best_economic_cost": float(np.min(objectives[:, 0])),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Smoke-test the pymoo upper search -> OEMOF/Pyomo lower dispatch -> solver path"
    )
    parser.add_argument("--case", choices=["german", "songshan_lake"], default="german")
    parser.add_argument(
        "--solver",
        choices=["gurobi_direct", "highs"],
        default="highs",
        help="Use highs for a license-free check or gurobi_direct to verify Gurobi access",
    )
    parser.add_argument("--pop-size", type=int, default=4)
    parser.add_argument("--n-gen", type=int, default=1)
    parser.add_argument("--seed", type=int, default=20260618)
    parser.add_argument("--max-typical-days", type=int, default=1)
    parser.add_argument("--output", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    output_dir = run_experiment(
        case_name=args.case,
        mode="custom",
        methods=["std"],
        solver=args.solver,
        pop_size=args.pop_size,
        n_gen=args.n_gen,
        seed=args.seed,
        workers=1,
        output=args.output,
        max_typical_days=args.max_typical_days,
    )
    summary = verify_smoke_output(output_dir)
    print("Bilevel smoke passed")
    print(f"  solver path: {', '.join(summary['solver_names'])}")
    print(f"  Pareto candidates: {summary['candidate_count']}")
    print(f"  best economic cost: {summary['best_economic_cost']:.6f}")
    print(f"  output: {summary['output_dir']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
