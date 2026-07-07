from __future__ import annotations

from dataclasses import dataclass, field
from time import perf_counter

import numpy as np
from pymoo.algorithms.moo.nsga2 import NSGA2
from pymoo.algorithms.soo.nonconvex.de import DE
from pymoo.optimize import minimize

from .evaluator import evaluate_vector
from .problem import CCHPPymooProblem


@dataclass
class MethodResult:
    method: str
    X: np.ndarray
    F: np.ndarray
    runtime_seconds: float
    indicators: list[dict[str, float]] = field(default_factory=list)


def run_method(
    *,
    method: str,
    case_config: dict,
    solver_names: list[str],
    pop_size: int,
    n_gen: int,
    seed: int,
    workers: int = 1,
    max_typical_days: int | None = None,
) -> MethodResult:
    problem = CCHPPymooProblem(
        method=method,
        case_config=case_config,
        solver_names=solver_names,
        workers=workers,
        max_typical_days=max_typical_days,
    )
    algorithm = _algorithm_for(method, pop_size)
    started = perf_counter()
    try:
        result = minimize(
            problem,
            algorithm,
            ("n_gen", n_gen),
            seed=seed,
            verbose=False,
            save_history=False,
        )
        runtime = perf_counter() - started
        X = np.atleast_2d(result.X).astype(float)
        F = np.atleast_2d(result.F).astype(float)
        indicators = collect_indicators(
            X,
            method=method,
            case_config=case_config,
            solver_names=solver_names,
            max_typical_days=max_typical_days,
        )
        return MethodResult(method=method, X=X, F=F, runtime_seconds=runtime, indicators=indicators)
    finally:
        problem.close()


def _algorithm_for(method: str, pop_size: int):
    if method == "economic_only":
        return DE(pop_size=pop_size)
    return NSGA2(pop_size=pop_size)


def collect_indicators(
    X,
    *,
    method: str,
    case_config: dict,
    solver_names: list[str],
    max_typical_days: int | None = None,
) -> list[dict[str, float]]:
    matrix = np.atleast_2d(np.asarray(X, dtype=float))
    indicators: list[dict[str, float]] = []
    for row in matrix:
        result = evaluate_vector(
            row.tolist(),
            method=method,
            case_config=case_config,
            solver_names=solver_names,
            max_typical_days=max_typical_days,
        )
        indicators.append(result.indicators if result.status == "ok" else {})
    return indicators
