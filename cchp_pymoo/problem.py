from __future__ import annotations

from concurrent.futures import Executor, ProcessPoolExecutor

from .runtime import configure_single_threaded_numerics

configure_single_threaded_numerics()

import numpy as np
from pymoo.core.problem import Problem

from .evaluator import evaluate_vector


class CCHPPymooProblem(Problem):
    def __init__(
        self,
        *,
        method: str,
        case_config: dict,
        solver_names: list[str],
        workers: int = 1,
        max_typical_days: int | None = None,
    ):
        self.method = method
        self.case_config = case_config
        self.solver_names = solver_names
        self.workers = workers
        self.max_typical_days = max_typical_days
        self.executor = ProcessPoolExecutor(max_workers=int(workers)) if workers and workers > 1 else None
        n_var = 11 if case_config.get("enable_carnot_battery", False) else 9
        n_obj = 1 if method == "economic_only" else 2
        super().__init__(
            n_var=n_var,
            n_obj=n_obj,
            n_ieq_constr=0,
            xl=np.zeros(n_var),
            xu=np.array(_upper_bounds(case_config, n_var), dtype=float),
        )

    def _evaluate(self, X, out, *args, **kwargs):
        out["F"] = evaluate_population(
            X,
            method=self.method,
            case_config=self.case_config,
            solver_names=self.solver_names,
            workers=self.workers,
            executor=self.executor,
            max_typical_days=self.max_typical_days,
        )

    def close(self) -> None:
        if self.executor is not None:
            self.executor.shutdown(wait=True, cancel_futures=False)
            self.executor = None


def evaluate_population(
    X,
    *,
    method: str,
    case_config: dict,
    solver_names: list[str],
    workers: int = 1,
    executor: Executor | None = None,
    max_typical_days: int | None = None,
) -> np.ndarray:
    matrix = np.asarray(X, dtype=float)
    payloads = [
        (row.tolist(), method, case_config, solver_names, max_typical_days)
        for row in matrix
    ]
    if workers and workers > 1 and len(payloads) > 1:
        if executor is not None:
            rows = list(executor.map(_evaluate_vector_payload, payloads))
        else:
            with ProcessPoolExecutor(max_workers=int(workers)) as owned_executor:
                rows = list(owned_executor.map(_evaluate_vector_payload, payloads))
    else:
        rows = [_evaluate_vector_payload(payload) for payload in payloads]
    return np.array(rows, dtype=float)


def _evaluate_vector_payload(payload) -> list[float]:
    row, method, case_config, solver_names, max_typical_days = payload
    return evaluate_vector(
        row,
        method=method,
        case_config=case_config,
        solver_names=solver_names,
        max_typical_days=max_typical_days,
    ).objectives


def _upper_bounds(case_config: dict, n_var: int) -> list[float]:
    bounds = list(case_config["var_ub"])
    if n_var == 11:
        bounds.extend(
            [
                case_config.get("cb_power_ub", 2000),
                case_config.get("cb_capacity_ub", 10000),
            ]
        )
    return bounds
