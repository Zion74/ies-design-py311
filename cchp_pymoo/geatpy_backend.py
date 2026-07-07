from __future__ import annotations

import random
from concurrent.futures import ProcessPoolExecutor
from time import perf_counter

from .runtime import configure_single_threaded_numerics

configure_single_threaded_numerics()

import geatpy as ea
import numpy as np

from .algorithms import MethodResult, collect_indicators
from .problem import evaluate_population


class CCHPGeatpyProblem(ea.Problem):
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
        var_types = [0] * n_var
        lower_bounds = [0.0] * n_var
        upper_bounds = _upper_bounds(case_config, n_var)
        lower_inclusive = [1] * n_var
        upper_inclusive = [1] * n_var
        super().__init__(
            "CCHPGeatpyProblem",
            n_obj,
            [1] * n_obj,
            n_var,
            var_types,
            lower_bounds,
            upper_bounds,
            lower_inclusive,
            upper_inclusive,
        )

    def aimFunc(self, pop):
        pop.ObjV = evaluate_population(
            pop.Phen,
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


def run_geatpy_method(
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
    random.seed(seed)
    np.random.seed(seed)
    problem = CCHPGeatpyProblem(
        method=method,
        case_config=case_config,
        solver_names=solver_names,
        workers=workers,
        max_typical_days=max_typical_days,
    )
    field = ea.crtfld("RI", problem.varTypes, problem.ranges, problem.borders)
    population = ea.Population("RI", field, pop_size)
    algorithm = _algorithm_for(method, problem, population)
    algorithm.MAXGEN = n_gen
    algorithm.logTras = 0
    started = perf_counter()
    try:
        result = ea.optimize(
            algorithm,
            verbose=False,
            drawing=0,
            outputMsg=False,
            drawLog=False,
            saveFlag=False,
        )
        runtime = perf_counter() - started
        X = np.atleast_2d(result["Vars"]).astype(float)
        F = np.atleast_2d(result["ObjV"]).astype(float)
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


def _algorithm_for(method: str, problem: CCHPGeatpyProblem, population):
    if method == "economic_only":
        return ea.soea_DE_rand_1_bin_templet(problem, population)
    return ea.moea_NSGA2_templet(problem, population)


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
