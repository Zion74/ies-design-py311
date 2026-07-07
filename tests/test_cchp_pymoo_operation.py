from cchp_pymoo.operation_solph06 import OperationModel
from cchp_pymoo.solver import is_solver_available


def _sample_model(solver_names):
    periods = 24
    model = OperationModel(
        "01/01/2019",
        periods,
        [0.5] * periods,
        [0.25] * periods,
        [100.0] * periods,
        [80.0] * periods,
        [50.0] * periods,
        [30.0] * periods,
        [20.0] * periods,
        500,
        200,
        100,
        100,
        500,
        200,
        100,
        solver_names=solver_names,
    )
    model.optimise()
    return model


def test_operation_solph06_solves_24h_with_highs():
    model = _sample_model(["highs"])
    assert model.solver_used == "highs"
    assert model.get_objective_value() > 0
    results = model.get_complementary_results()
    assert len(results["grid"]) == 24
    assert len(results["gas"]) == 24
    assert len(results["gt_ele"]) == 24
    assert sum(results["grid"]) > 0
    assert sum(results["gas"]) >= 0


def test_operation_solph06_solves_24h_with_gurobi_when_available():
    if not is_solver_available("gurobi_direct"):
        return
    model = _sample_model(["gurobi_direct"])
    assert model.solver_used == "gurobi_direct"
    assert model.get_objective_value() > 0
