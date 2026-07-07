from cchp_pymoo.solver import is_solver_available, preferred_solver_names


def test_explicit_solver_order_is_preserved():
    assert preferred_solver_names("highs") == ["highs"]


def test_default_solver_order_contains_available_open_source_or_gurobi_solver():
    names = preferred_solver_names()
    assert names
    assert names[0] in {"gurobi_direct", "highs"}
    assert any(is_solver_available(name) for name in names)

