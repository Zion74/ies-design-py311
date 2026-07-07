from __future__ import annotations

import time
from pathlib import Path

from case_config import get_case

from .algorithms import MethodResult, run_method
from .results import export_experiment
from .solver import preferred_solver_names


PRESETS = {
    "test": {"pop_size": 10, "n_gen": 5, "methods": ["std", "euclidean"]},
    "quick": {"pop_size": 20, "n_gen": 20, "methods": ["std", "euclidean", "economic_only"]},
    "full": {"pop_size": 80, "n_gen": 150, "methods": ["std", "euclidean", "pearson", "ssr", "economic_only"]},
}


def run_experiment(
    *,
    case_name: str,
    mode: str,
    methods: list[str] | None,
    solver: str | None,
    pop_size: int | None,
    n_gen: int | None,
    seed: int,
    workers: int,
    output: str | None,
    max_typical_days: int | None = None,
) -> Path:
    case_config = get_case(case_name)
    preset = PRESETS.get(mode, PRESETS["test"])
    active_methods = methods or list(preset["methods"])
    active_pop_size = pop_size or int(preset["pop_size"])
    active_n_gen = n_gen or int(preset["n_gen"])
    solver_names = preferred_solver_names(solver)
    output_dir = Path(output) if output else _default_output_dir(case_name)

    results: dict[str, MethodResult] = {}
    for method in active_methods:
        result = run_method(
            method=method,
            case_config=case_config,
            solver_names=solver_names,
            pop_size=active_pop_size,
            n_gen=active_n_gen,
            seed=seed,
            workers=workers,
            max_typical_days=max_typical_days,
        )
        results[method] = result
        print(f"Method {method} completed: {result.runtime_seconds:.2f}s")
        export_experiment(
            output_dir=output_dir,
            case_name=case_name,
            methods=active_methods,
            solver_names=solver_names,
            seed=seed,
            pop_size=active_pop_size,
            n_gen=active_n_gen,
            results=results,
            case_config=case_config,
        )

    export_experiment(
        output_dir=output_dir,
        case_name=case_name,
        methods=active_methods,
        solver_names=solver_names,
        seed=seed,
        pop_size=active_pop_size,
        n_gen=active_n_gen,
        results=results,
        case_config=case_config,
    )
    print(f"Result directory: {output_dir}")
    return output_dir


def _default_output_dir(case_name: str) -> Path:
    stamp = time.strftime("%Y%m%d_%H%M%S")
    return Path("Results_py311") / f"CCHP_pymoo_{case_name}_{stamp}"
