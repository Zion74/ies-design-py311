import json
import subprocess
import sys

import pandas as pd


def _write_fixture_result(root):
    (root / "Std").mkdir(parents=True)
    (root / "Euclidean").mkdir(parents=True)
    pd.DataFrame(
        [
            {"Solution_ID": 0, "Economic_Cost": 100.0, "Matching_Index": 10.0, "PV": 1.0, "WT": 0.0},
            {"Solution_ID": 1, "Economic_Cost": 130.0, "Matching_Index": 7.0, "PV": 2.0, "WT": 0.0},
            {"Solution_ID": 2, "Economic_Cost": 180.0, "Matching_Index": 4.0, "PV": 3.0, "WT": 0.0},
            {"Solution_ID": 3, "Economic_Cost": 1e12, "Matching_Index": 1e12, "PV": 9.0, "WT": 0.0},
        ]
    ).to_csv(root / "Std" / "Pareto_Std.csv", index=False)
    pd.DataFrame(
        [
            {"Solution_ID": 0, "Economic_Cost": 110.0, "Matching_Index": 9.0, "PV": 1.5, "WT": 0.0},
            {"Solution_ID": 1, "Economic_Cost": 150.0, "Matching_Index": 5.0, "PV": 2.5, "WT": 0.0},
            {"Solution_ID": 2, "Economic_Cost": 200.0, "Matching_Index": 3.0, "PV": 3.5, "WT": 0.0},
        ]
    ).to_csv(root / "Euclidean" / "Pareto_Euclidean.csv", index=False)
    (root / "run_metadata.json").write_text(
        json.dumps(
            {
                "backend": "pymoo",
                "case": "fixture",
                "methods": ["std", "euclidean"],
                "solver_names": ["highs"],
                "seed": 1,
                "pop_size": 4,
                "n_gen": 2,
            }
        ),
        encoding="utf-8",
    )


def test_postprocess_result_directory_writes_metrics_recommendations_and_report(tmp_path):
    from cchp_pymoo.postprocess import postprocess_result_dir

    _write_fixture_result(tmp_path)

    outputs = postprocess_result_dir(tmp_path)

    assert outputs.output_dir == tmp_path / "postprocess"
    assert outputs.metrics_csv.exists()
    assert outputs.recommendations_csv.exists()
    assert outputs.representatives_csv.exists()
    assert outputs.report_md.exists()

    metrics = pd.read_csv(outputs.metrics_csv)
    assert set(metrics["method"]) == {"std", "euclidean"}
    assert metrics.loc[metrics["method"] == "std", "n_infeasible"].item() == 1
    assert (metrics["hv_norm"] > 0).all()
    assert (metrics["igd"] >= 0).all()
    assert (metrics["gd"] >= 0).all()

    recommendations = pd.read_csv(outputs.recommendations_csv)
    assert set(recommendations["profile"]) == {"low_cost", "balanced", "matching_priority"}
    assert {"method", "Solution_ID", "Economic_Cost", "Matching_Index", "score"}.issubset(recommendations.columns)

    representatives = pd.read_csv(outputs.representatives_csv)
    assert {"min_cost", "best_match", "balanced"}.issubset(set(representatives["role"]))

    report = outputs.report_md.read_text(encoding="utf-8")
    assert "Pareto 后处理报告" in report
    assert "MCDM 推荐方案" in report


def test_run_postprocess_cli_writes_expected_files(tmp_path):
    _write_fixture_result(tmp_path)

    completed = subprocess.run(
        [
            sys.executable,
            "run_postprocess.py",
            "--result-dir",
            str(tmp_path),
        ],
        text=True,
        capture_output=True,
        check=True,
    )

    assert "postprocess_report.md" in completed.stdout
    assert (tmp_path / "postprocess" / "pareto_metrics.csv").exists()
    assert (tmp_path / "postprocess" / "mcdm_recommendations.csv").exists()
    assert (tmp_path / "postprocess" / "pareto_front.png").exists()


def test_postprocess_many_result_dirs_writes_comparison_outputs(tmp_path):
    from cchp_pymoo.postprocess import postprocess_many_result_dirs

    run_a = tmp_path / "run_a"
    run_b = tmp_path / "run_b"
    out = tmp_path / "comparison"
    _write_fixture_result(run_a)
    _write_fixture_result(run_b)
    metadata_b = json.loads((run_b / "run_metadata.json").read_text(encoding="utf-8"))
    metadata_b["backend"] = "geatpy"
    (run_b / "run_metadata.json").write_text(json.dumps(metadata_b), encoding="utf-8")

    outputs = postprocess_many_result_dirs([run_a, run_b], output_dir=out)

    assert outputs.output_dir == out
    assert outputs.comparison_csv.exists()
    assert outputs.overlay_png.exists()
    assert outputs.report_md.exists()
    comparison = pd.read_csv(outputs.comparison_csv)
    assert set(comparison["backend"]) == {"pymoo", "geatpy"}
    assert set(comparison["method"]) == {"std", "euclidean"}
