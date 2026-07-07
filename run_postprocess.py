from __future__ import annotations

import argparse

from cchp_pymoo.postprocess import postprocess_many_result_dirs, postprocess_result_dir


def main() -> int:
    parser = argparse.ArgumentParser(description="Postprocess py311 CCHP Pareto result directories")
    parser.add_argument("--result-dir", default=None, help="A py311 result directory containing Pareto CSV files")
    parser.add_argument("--result-dirs", nargs="+", default=None, help="Multiple py311 result directories to compare")
    parser.add_argument("--out", default=None, help="Output directory. Defaults to <result-dir>/postprocess")
    parser.add_argument("--infeasible-threshold", type=float, default=1e8)
    parser.add_argument("--plot-format", default="png", choices=["png", "pdf", "svg"])
    args = parser.parse_args()

    if args.result_dirs:
        if not args.out:
            parser.error("--out is required when using --result-dirs")
        outputs = postprocess_many_result_dirs(
            args.result_dirs,
            output_dir=args.out,
            infeasible_threshold=args.infeasible_threshold,
            plot_format=args.plot_format,
        )
        print(f"comparison: {outputs.comparison_csv}")
        print(f"overlay: {outputs.overlay_png}")
        print(f"report: {outputs.report_md}")
        return 0
    if not args.result_dir:
        parser.error("Either --result-dir or --result-dirs is required")

    outputs = postprocess_result_dir(
        args.result_dir,
        output_dir=args.out,
        infeasible_threshold=args.infeasible_threshold,
        plot_format=args.plot_format,
    )
    print(f"metrics: {outputs.metrics_csv}")
    print(f"mcdm: {outputs.recommendations_csv}")
    print(f"representatives: {outputs.representatives_csv}")
    print(f"plot: {outputs.pareto_png}")
    print(f"report: {outputs.report_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
