import json

import numpy as np
import pytest

from run_bilevel_smoke import PENALTY_OBJECTIVE, verify_smoke_output


def _write_smoke_output(tmp_path, objectives):
    std_dir = tmp_path / "Std"
    std_dir.mkdir()
    np.savetxt(
        std_dir / "ObjV_Std.csv",
        np.atleast_2d(objectives),
        delimiter=",",
        header="Economic_Cost,Matching_Index",
        comments="",
    )
    (std_dir / "Phen_Std.csv").write_text("PV,WT\n1,2\n", encoding="utf-8")
    (std_dir / "Pareto_Std.csv").write_text(
        "Solution_ID,Economic_Cost\n0,123\n", encoding="utf-8"
    )
    (tmp_path / "run_metadata.json").write_text(
        json.dumps({"solver_names": ["highs"]}), encoding="utf-8"
    )


def test_verify_smoke_output_accepts_solved_candidates(tmp_path):
    _write_smoke_output(tmp_path, [[123.0, 4.5]])
    summary = verify_smoke_output(tmp_path)
    assert summary["solver_names"] == ["highs"]
    assert summary["candidate_count"] == 1
    assert summary["best_economic_cost"] == 123.0


def test_verify_smoke_output_rejects_all_penalties(tmp_path):
    _write_smoke_output(tmp_path, [[PENALTY_OBJECTIVE, PENALTY_OBJECTIVE]])
    with pytest.raises(RuntimeError, match="lower-model penalty"):
        verify_smoke_output(tmp_path)
