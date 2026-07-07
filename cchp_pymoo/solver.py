from __future__ import annotations

from functools import lru_cache


@lru_cache(maxsize=None)
def is_solver_available(name: str) -> bool:
    if name == "highs":
        try:
            import highspy  # noqa: F401
        except Exception:
            return False
    if name == "gurobi_direct":
        try:
            import gurobipy  # noqa: F401
        except Exception:
            return False
    try:
        import pyomo.environ as pyo

        return bool(pyo.SolverFactory(name).available(False))
    except Exception:
        return False


def preferred_solver_names(requested: str | None = None) -> list[str]:
    if requested:
        return [requested]
    if is_solver_available("gurobi_direct"):
        return ["gurobi_direct", "highs"]
    return ["highs"]

