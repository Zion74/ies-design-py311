from pathlib import Path

from build_model_from_yaml import (
    PROJECT_ROOT,
    build_model_from_yaml,
    build_summary,
    export_yaml_model_build,
)


TOBACCO_SCENARIO = (
    PROJECT_ROOT
    / "松山湖"
    / "单元模块库"
    / "ies_design"
    / "scenarios"
    / "tobacco_factory"
    / "scenario.yaml"
)


def test_build_model_from_yaml_returns_oemof_and_pyomo_models():
    build = build_model_from_yaml(
        TOBACCO_SCENARIO,
        periods=3,
        accept_default_bounds=True,
    )

    summary = build_summary(build)
    assert summary["scenario_id"] == "tobacco_factory_001"
    assert summary["oemof_node_count"] > 0
    assert summary["pyomo_variable_count"] > 0
    assert summary["pyomo_constraint_count"] > 0
    assert build.energy_system is not None
    assert build.optimization_model is not None


def test_export_yaml_model_build_writes_collaboration_artifacts(tmp_path: Path):
    build = build_model_from_yaml(
        TOBACCO_SCENARIO,
        periods=3,
        accept_default_bounds=True,
    )

    outputs = export_yaml_model_build(build, tmp_path)

    assert set(outputs) == {
        "resolved_scenario",
        "model_spec",
        "dispatch_spec",
        "build_summary",
    }
    assert all(path.exists() for path in outputs.values())
    assert "yaml_model_build.v1" in outputs["build_summary"].read_text(encoding="utf-8")


def test_build_model_from_yaml_can_solve_with_highs():
    build = build_model_from_yaml(
        TOBACCO_SCENARIO,
        periods=3,
        accept_default_bounds=True,
        solve=True,
        solver_names=["highs"],
    )

    assert build.solve_result is not None
    assert build.solve_result["dispatch_solved"] is True
    assert build.solve_result["solver"] == "highs"
    assert build.solve_result["termination_condition"] == "optimal"
