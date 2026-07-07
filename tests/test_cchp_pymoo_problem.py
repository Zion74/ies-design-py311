import numpy as np

from case_config import get_case
from cchp_pymoo.algorithms import run_method
from cchp_pymoo.problem import CCHPPymooProblem, evaluate_population


def test_pymoo_problem_evaluates_population_shape_for_std():
    problem = CCHPPymooProblem(
        method="std",
        case_config=get_case("german"),
        solver_names=["highs"],
        workers=1,
        max_typical_days=1,
    )
    out = {}
    problem._evaluate(np.array([[1000, 1000, 1000, 300, 300, 300, 500, 500, 500]], dtype=float), out)
    assert out["F"].shape == (1, 2)
    assert out["F"][0, 0] > 0
    assert out["F"][0, 1] >= 0


def test_run_method_completes_tiny_nsga2_run():
    result = run_method(
        method="std",
        case_config=get_case("german"),
        solver_names=["highs"],
        pop_size=4,
        n_gen=2,
        seed=20260618,
        workers=1,
        max_typical_days=1,
    )
    assert result.method == "std"
    assert result.X.shape[1] == 9
    assert result.F.shape[1] == 2
    assert result.runtime_seconds >= 0


def test_run_method_completes_tiny_de_run_for_economic_only():
    result = run_method(
        method="economic_only",
        case_config=get_case("german"),
        solver_names=["highs"],
        pop_size=4,
        n_gen=2,
        seed=20260618,
        workers=1,
        max_typical_days=1,
    )
    assert result.method == "economic_only"
    assert result.X.shape[1] == 9
    assert result.F.shape[1] == 1


def test_evaluate_population_supports_two_process_workers():
    F = evaluate_population(
        np.array(
            [
                [1000, 1000, 1000, 300, 300, 300, 500, 500, 500],
                [1200, 800, 900, 250, 280, 260, 400, 450, 420],
            ],
            dtype=float,
        ),
        method="std",
        case_config=get_case("german"),
        solver_names=["highs"],
        workers=2,
        max_typical_days=1,
    )
    assert F.shape == (2, 2)
    assert np.all(F[:, 0] > 0)


def test_evaluate_population_reuses_supplied_executor(monkeypatch):
    calls = []

    class DummyExecutor:
        def map(self, func, payloads):
            calls.append(list(payloads))
            return [[1.0, 2.0] for _ in calls[-1]]

    monkeypatch.setattr(
        "cchp_pymoo.problem._evaluate_vector_payload",
        lambda payload: [9.0, 9.0],
    )
    F = evaluate_population(
        np.array(
            [
                [1000, 1000, 1000, 300, 300, 300, 500, 500, 500],
                [1200, 800, 900, 250, 280, 260, 400, 450, 420],
            ],
            dtype=float,
        ),
        method="std",
        case_config=get_case("german"),
        solver_names=["highs"],
        workers=2,
        executor=DummyExecutor(),
        max_typical_days=1,
    )
    assert F.shape == (2, 2)
    assert calls and len(calls[0]) == 2
    assert np.all(F == np.array([[1.0, 2.0], [1.0, 2.0]]))


def test_pymoo_problem_closes_owned_executor(monkeypatch):
    class DummyExecutor:
        def __init__(self, max_workers):
            self.max_workers = max_workers
            self.closed = False

        def shutdown(self, wait=True, cancel_futures=False):
            self.closed = True

    monkeypatch.setattr("cchp_pymoo.problem.ProcessPoolExecutor", DummyExecutor)
    problem = CCHPPymooProblem(
        method="std",
        case_config=get_case("german"),
        solver_names=["highs"],
        workers=2,
        max_typical_days=1,
    )
    executor = problem.executor
    assert executor.max_workers == 2

    problem.close()

    assert executor.closed is True
    assert problem.executor is None
