from case_config import get_case
from cchp_pymoo.evaluator import evaluate_vector


GERMAN_TEST_VECTOR = [1000, 1000, 1000, 300, 300, 300, 500, 500, 500]


def test_economic_only_returns_one_finite_objective_for_german_vector():
    cfg = get_case("german")
    result = evaluate_vector(
        GERMAN_TEST_VECTOR,
        method="economic_only",
        case_config=cfg,
        solver_names=["highs"],
        max_typical_days=1,
    )
    assert result.status == "ok"
    assert len(result.objectives) == 1
    assert result.objectives[0] > 0


def test_std_returns_two_finite_objectives_for_german_vector():
    cfg = get_case("german")
    result = evaluate_vector(
        GERMAN_TEST_VECTOR,
        method="std",
        case_config=cfg,
        solver_names=["highs"],
        max_typical_days=1,
    )
    assert result.status == "ok"
    assert len(result.objectives) == 2
    assert result.objectives[0] > 0
    assert result.objectives[1] >= 0


def test_evaluate_vector_returns_source_side_carbon_indicators():
    cfg = get_case("german")
    cfg["emission_factors"] = {
        "grid": 1.0,
        "gas": 0.2,
        "heat_source": 0.0,
        "cool_source": 0.0,
    }
    result = evaluate_vector(
        GERMAN_TEST_VECTOR,
        method="std",
        case_config=cfg,
        solver_names=["highs"],
        max_typical_days=1,
    )
    assert result.status == "ok"
    assert result.indicators["annual_carbon_emission_kg"] > 0
    assert result.indicators["annual_grid_emission_kg"] >= 0
    assert result.indicators["annual_gas_emission_kg"] >= 0
    assert result.indicators["annual_carbon_emission_kg"] == (
        result.indicators["annual_grid_emission_kg"]
        + result.indicators["annual_gas_emission_kg"]
        + result.indicators["annual_heat_source_emission_kg"]
        + result.indicators["annual_cool_source_emission_kg"]
    )


def test_evaluate_vector_accepts_time_varying_grid_emission_factor():
    cfg = get_case("german")
    cfg["emission_factors"] = {
        "grid": [0.1 + hour * 0.01 for hour in range(24)],
        "gas": 0.2,
    }
    result = evaluate_vector(
        GERMAN_TEST_VECTOR,
        method="economic_only",
        case_config=cfg,
        solver_names=["highs"],
        max_typical_days=1,
    )
    assert result.status == "ok"
    assert result.indicators["annual_carbon_emission_kg"] > 0


def test_invalid_carnot_ep_ratio_returns_penalty():
    cfg = get_case("german")
    cfg["enable_carnot_battery"] = True
    result = evaluate_vector(
        GERMAN_TEST_VECTOR + [100, 100],
        method="std",
        case_config=cfg,
        solver_names=["highs"],
        max_typical_days=1,
    )
    assert result.status == "penalty"
    assert result.objectives == [1e10, 1e10]
