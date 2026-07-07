import csv
import json
import subprocess
import sys


def test_run_pymoo_cli_writes_result_files(tmp_path):
    cmd = [
        sys.executable,
        "run_pymoo.py",
        "--case",
        "german",
        "--mode",
        "custom",
        "--methods",
        "std",
        "--solver",
        "highs",
        "--pop-size",
        "4",
        "--n-gen",
        "2",
        "--seed",
        "20260618",
        "--max-typical-days",
        "1",
        "--output",
        str(tmp_path),
    ]
    completed = subprocess.run(cmd, text=True, capture_output=True, check=True)
    assert "Method std completed" in completed.stdout
    assert (tmp_path / "Std" / "ObjV_Std.csv").exists()
    assert (tmp_path / "Std" / "Phen_Std.csv").exists()
    pareto_path = tmp_path / "Std" / "Pareto_Std.csv"
    assert pareto_path.exists()
    with pareto_path.open(encoding="utf-8", newline="") as handle:
        row = next(csv.DictReader(handle))
    assert "Carbon_Emission_kg" in row
    assert "Grid_Emission_kg" in row
    assert "Gas_Emission_kg" in row
    metadata = json.loads((tmp_path / "run_metadata.json").read_text(encoding="utf-8"))
    assert metadata["case"] == "german"
    assert metadata["methods"] == ["std"]
    assert "emission_factors" in metadata
