from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd


METHOD_DIRS = {
    "economic_only": "Economic_only",
    "std": "Std",
    "euclidean": "Euclidean",
    "pearson": "Pearson",
    "ssr": "SSR",
}

PROFILE_WEIGHTS = {
    "low_cost": (0.75, 0.25),
    "balanced": (0.50, 0.50),
    "matching_priority": (0.25, 0.75),
}


@dataclass
class PostprocessOutputs:
    output_dir: Path
    metrics_csv: Path
    recommendations_csv: Path
    representatives_csv: Path
    report_md: Path
    pareto_png: Path


@dataclass
class MultiPostprocessOutputs:
    output_dir: Path
    comparison_csv: Path
    overlay_png: Path
    report_md: Path


def postprocess_many_result_dirs(
    result_dirs: list[str | Path],
    *,
    output_dir: str | Path,
    infeasible_threshold: float = 1e8,
    plot_format: str = "png",
) -> MultiPostprocessOutputs:
    result_paths = [Path(item) for item in result_dirs]
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    rows = []
    frames_by_label: dict[str, dict[str, pd.DataFrame]] = {}
    for result_path in result_paths:
        single = postprocess_result_dir(
            result_path,
            infeasible_threshold=infeasible_threshold,
            plot_format=plot_format,
        )
        metadata = _read_metadata(result_path)
        label = _result_label(result_path, metadata)
        frames_by_label[label] = load_pareto_frames(result_path, infeasible_threshold=infeasible_threshold)
        metrics = pd.read_csv(single.metrics_csv)
        for _, metric in metrics.iterrows():
            row = metric.to_dict()
            row.update(
                {
                    "result_dir": str(result_path),
                    "label": label,
                    "backend": metadata.get("backend", "unknown"),
                    "case": metadata.get("case", "unknown"),
                    "seed": metadata.get("seed", ""),
                    "solver_names": ",".join(metadata.get("solver_names", [])),
                }
            )
            rows.append(row)

    comparison = pd.DataFrame(rows)
    comparison_csv = out / "backend_method_comparison.csv"
    overlay_png = out / f"pareto_overlay.{plot_format}"
    report_md = out / "comparison_report.md"

    comparison.to_csv(comparison_csv, index=False, encoding="utf-8-sig")
    render_overlay_plot(frames_by_label, overlay_png)
    render_comparison_report(comparison, report_md)

    return MultiPostprocessOutputs(
        output_dir=out,
        comparison_csv=comparison_csv,
        overlay_png=overlay_png,
        report_md=report_md,
    )


def postprocess_result_dir(
    result_dir: str | Path,
    *,
    output_dir: str | Path | None = None,
    infeasible_threshold: float = 1e8,
    plot_format: str = "png",
) -> PostprocessOutputs:
    result_path = Path(result_dir)
    out = Path(output_dir) if output_dir else result_path / "postprocess"
    out.mkdir(parents=True, exist_ok=True)

    method_frames = load_pareto_frames(result_path, infeasible_threshold=infeasible_threshold)
    if not method_frames:
        raise ValueError(f"No Pareto CSV files found under {result_path}")

    reference_front = build_reference_front(method_frames)
    metrics = compute_metrics(method_frames, reference_front)
    recommendations = select_mcdm_recommendations(method_frames)
    representatives = select_representative_solutions(method_frames)

    metrics_csv = out / "pareto_metrics.csv"
    recommendations_csv = out / "mcdm_recommendations.csv"
    representatives_csv = out / "representative_solutions.csv"
    report_md = out / "postprocess_report.md"
    pareto_png = out / f"pareto_front.{plot_format}"

    metrics.to_csv(metrics_csv, index=False, encoding="utf-8-sig")
    recommendations.to_csv(recommendations_csv, index=False, encoding="utf-8-sig")
    representatives.to_csv(representatives_csv, index=False, encoding="utf-8-sig")
    render_pareto_plot(method_frames, pareto_png)
    render_report(
        result_path,
        metrics,
        recommendations,
        representatives,
        report_md,
    )

    return PostprocessOutputs(
        output_dir=out,
        metrics_csv=metrics_csv,
        recommendations_csv=recommendations_csv,
        representatives_csv=representatives_csv,
        report_md=report_md,
        pareto_png=pareto_png,
    )


def _result_label(result_path: Path, metadata: dict) -> str:
    backend = metadata.get("backend", "unknown")
    case = metadata.get("case", "unknown")
    seed = metadata.get("seed", "")
    return f"{backend}_{case}_{seed}_{result_path.name}"


def load_pareto_frames(
    result_dir: Path,
    *,
    infeasible_threshold: float = 1e8,
) -> dict[str, pd.DataFrame]:
    frames: dict[str, pd.DataFrame] = {}
    for method, folder in METHOD_DIRS.items():
        method_dir = result_dir / folder
        if not method_dir.is_dir():
            continue
        csv_path = method_dir / f"Pareto_{folder}.csv"
        clean_path = method_dir / f"Pareto_{folder}_clean.csv"
        if clean_path.exists():
            csv_path = clean_path
        if not csv_path.exists():
            continue
        df = pd.read_csv(csv_path)
        if "Economic_Cost" not in df.columns:
            continue
        if "Matching_Index" not in df.columns:
            continue
        df = df.copy()
        df["_method"] = method
        df["_source_file"] = str(csv_path)
        df["_raw_count"] = len(df)
        df = df[df["Economic_Cost"] <= infeasible_threshold].copy()
        if not df.empty:
            frames[method] = df
    return frames


def build_reference_front(method_frames: dict[str, pd.DataFrame]) -> np.ndarray:
    points = np.vstack(
        [frame[["Economic_Cost", "Matching_Index"]].to_numpy(dtype=float) for frame in method_frames.values()]
    )
    return nondominated(points)


def compute_metrics(method_frames: dict[str, pd.DataFrame], reference_front: np.ndarray) -> pd.DataFrame:
    all_points = np.vstack(
        [frame[["Economic_Cost", "Matching_Index"]].to_numpy(dtype=float) for frame in method_frames.values()]
    )
    ideal = np.nanmin(all_points, axis=0)
    nadir = np.nanmax(all_points, axis=0)
    ref = np.array([1.1, 1.1], dtype=float)
    rows = []
    for method, frame in method_frames.items():
        points = frame[["Economic_Cost", "Matching_Index"]].to_numpy(dtype=float)
        nd = nondominated(points)
        scaled = scale_points(points, ideal, nadir)
        scaled_ref = scale_points(reference_front, ideal, nadir)
        rows.append(
            {
                "method": method,
                "n_raw": int(frame["_raw_count"].iloc[0]),
                "n_feasible": int(len(frame)),
                "n_infeasible": int(frame["_raw_count"].iloc[0] - len(frame)),
                "n_nondominated": int(len(nd)),
                "cost_min": float(np.nanmin(points[:, 0])),
                "cost_median": float(np.nanmedian(points[:, 0])),
                "matching_min": float(np.nanmin(points[:, 1])),
                "matching_median": float(np.nanmedian(points[:, 1])),
                "hv_norm": hypervolume_2d(scaled, ref_x=ref[0], ref_y=ref[1]) / float(ref[0] * ref[1]),
                "gd": generational_distance(scaled, scaled_ref),
                "igd": inverted_generational_distance(scaled, scaled_ref),
            }
        )
    return pd.DataFrame(rows).sort_values(["method"]).reset_index(drop=True)


def select_mcdm_recommendations(method_frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    combined = combine_frames(method_frames)
    scores = normalized_objectives(combined)
    rows = []
    for profile, (w_cost, w_match) in PROFILE_WEIGHTS.items():
        score = w_cost * scores[:, 0] + w_match * scores[:, 1]
        idx = int(np.nanargmin(score))
        row = combined.iloc[idx].to_dict()
        row.update(
            {
                "profile": profile,
                "weight_cost": w_cost,
                "weight_matching": w_match,
                "score": float(score[idx]),
            }
        )
        rows.append(row)
    return pd.DataFrame(rows)


def select_representative_solutions(method_frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    combined = combine_frames(method_frames)
    scores = normalized_objectives(combined)
    roles = {
        "min_cost": int(np.nanargmin(combined["Economic_Cost"].to_numpy(dtype=float))),
        "best_match": int(np.nanargmin(combined["Matching_Index"].to_numpy(dtype=float))),
        "balanced": int(np.nanargmin(np.linalg.norm(scores, axis=1))),
    }
    rows = []
    for role, idx in roles.items():
        row = combined.iloc[idx].to_dict()
        row["role"] = role
        rows.append(row)
    return pd.DataFrame(rows)


def combine_frames(method_frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    frames = []
    for method, frame in method_frames.items():
        out = frame.copy()
        out["method"] = method
        frames.append(out)
    combined = pd.concat(frames, ignore_index=True)
    if "Solution_ID" not in combined.columns:
        combined["Solution_ID"] = combined.index
    return combined


def normalized_objectives(frame: pd.DataFrame) -> np.ndarray:
    values = frame[["Economic_Cost", "Matching_Index"]].to_numpy(dtype=float)
    ideal = np.nanmin(values, axis=0)
    nadir = np.nanmax(values, axis=0)
    return scale_points(values, ideal, nadir)


def scale_points(points: np.ndarray, ideal: np.ndarray, nadir: np.ndarray) -> np.ndarray:
    denom = np.maximum(nadir - ideal, 1e-12)
    return np.clip((np.asarray(points, dtype=float) - ideal) / denom, 0.0, 1.1)


def nondominated(points: np.ndarray) -> np.ndarray:
    pts = np.asarray(points, dtype=float)
    keep = []
    for i, point in enumerate(pts):
        dominated = False
        for j, other in enumerate(pts):
            if i == j:
                continue
            if np.all(other <= point) and np.any(other < point):
                dominated = True
                break
        if not dominated:
            keep.append(point)
    return np.array(keep, dtype=float)


def hypervolume_2d(points: np.ndarray, *, ref_x: float, ref_y: float) -> float:
    pts = [(float(x), float(y)) for x, y in np.asarray(points, dtype=float) if x < ref_x and y < ref_y]
    if not pts:
        return 0.0
    pts.sort(key=lambda item: (item[0], item[1]))
    front = []
    best_y = math.inf
    for x, y in pts:
        if y < best_y:
            front.append((x, y))
            best_y = y
    area = 0.0
    for idx, (x, y) in enumerate(front):
        next_x = front[idx + 1][0] if idx + 1 < len(front) else ref_x
        area += max(0.0, next_x - x) * max(0.0, ref_y - y)
    return float(area)


def generational_distance(points: np.ndarray, reference_front: np.ndarray) -> float:
    if len(points) == 0 or len(reference_front) == 0:
        return float("nan")
    return float(np.mean([np.min(np.linalg.norm(reference_front - point, axis=1)) for point in points]))


def inverted_generational_distance(points: np.ndarray, reference_front: np.ndarray) -> float:
    if len(points) == 0 or len(reference_front) == 0:
        return float("nan")
    return float(np.mean([np.min(np.linalg.norm(points - ref, axis=1)) for ref in reference_front]))


def render_pareto_plot(method_frames: dict[str, pd.DataFrame], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7, 5))
    for method, frame in method_frames.items():
        ax.scatter(frame["Economic_Cost"], frame["Matching_Index"], label=method, s=36, alpha=0.78)
        nd = nondominated(frame[["Economic_Cost", "Matching_Index"]].to_numpy(dtype=float))
        if len(nd) > 1:
            nd = nd[np.argsort(nd[:, 0])]
            ax.plot(nd[:, 0], nd[:, 1], linewidth=1.2, alpha=0.85)
    ax.set_xlabel("Economic cost")
    ax.set_ylabel("Matching index")
    ax.set_title("Pareto front")
    ax.grid(True, linestyle=":", alpha=0.35)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def render_overlay_plot(frames_by_label: dict[str, dict[str, pd.DataFrame]], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 5.5))
    for label, method_frames in frames_by_label.items():
        for method, frame in method_frames.items():
            ax.scatter(
                frame["Economic_Cost"],
                frame["Matching_Index"],
                label=f"{label}:{method}",
                s=28,
                alpha=0.62,
            )
    ax.set_xlabel("Economic cost")
    ax.set_ylabel("Matching index")
    ax.set_title("Pareto overlay")
    ax.grid(True, linestyle=":", alpha=0.35)
    ax.legend(fontsize=7, loc="best")
    fig.tight_layout()
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def render_report(
    result_dir: Path,
    metrics: pd.DataFrame,
    recommendations: pd.DataFrame,
    representatives: pd.DataFrame,
    path: Path,
) -> None:
    metadata = _read_metadata(result_dir)
    lines = [
        "# Pareto 后处理报告",
        "",
        f"- 结果目录：`{result_dir}`",
        f"- 案例：`{metadata.get('case', 'unknown')}`",
        f"- 后端：`{metadata.get('backend', 'unknown')}`",
        f"- 求解器：`{', '.join(metadata.get('solver_names', []))}`",
        "",
        "## Pareto 指标",
        "",
        _markdown_table(metrics, ["method", "n_feasible", "n_infeasible", "cost_min", "matching_min", "hv_norm", "igd", "gd"]),
        "",
        "## MCDM 推荐方案",
        "",
        _markdown_table(
            recommendations,
            ["profile", "method", "Solution_ID", "Economic_Cost", "Matching_Index", "score"],
        ),
        "",
        "## 代表性方案",
        "",
        _markdown_table(
            representatives,
            ["role", "method", "Solution_ID", "Economic_Cost", "Matching_Index"],
        ),
        "",
        "## 说明",
        "",
        "- `hv_norm` 是对成本和匹配度归一化后的二维超体积，越大越好。",
        "- `igd` 和 `gd` 基于本结果目录内所有方法合并得到的近似参考前沿，越小越好。",
        "- MCDM 推荐使用归一化加权和：低成本、均衡、重匹配三种偏好。",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def render_comparison_report(comparison: pd.DataFrame, path: Path) -> None:
    summary = (
        comparison.groupby(["case", "backend", "method"], as_index=False)
        .agg(
            hv_norm_mean=("hv_norm", "mean"),
            igd_mean=("igd", "mean"),
            gd_mean=("gd", "mean"),
            cost_min=("cost_min", "min"),
            matching_min=("matching_min", "min"),
            n_feasible_mean=("n_feasible", "mean"),
        )
        .sort_values(["case", "method", "backend"])
    )
    lines = [
        "# py311 Pareto 对比报告",
        "",
        "## 汇总指标",
        "",
        _markdown_table(
            summary,
            ["case", "backend", "method", "n_feasible_mean", "cost_min", "matching_min", "hv_norm_mean", "igd_mean", "gd_mean"],
        ),
        "",
        "## 说明",
        "",
        "- 本报告读取多个 py311 结果目录的 `postprocess/pareto_metrics.csv` 汇总生成。",
        "- `hv_norm` 越大越好，`igd` 和 `gd` 越小越好。",
        "- 跨案例成本和匹配度量纲不同，应优先在同一 case 内比较。",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def _read_metadata(result_dir: Path) -> dict:
    path = result_dir / "run_metadata.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _markdown_table(frame: pd.DataFrame, columns: list[str]) -> str:
    available = [col for col in columns if col in frame.columns]
    rows = ["| " + " | ".join(available) + " |", "| " + " | ".join(["---"] * len(available)) + " |"]
    for _, row in frame[available].iterrows():
        values = []
        for col in available:
            value = row[col]
            if isinstance(value, float):
                values.append(f"{value:.6g}")
            else:
                values.append(str(value))
        rows.append("| " + " | ".join(values) + " |")
    return "\n".join(rows)
