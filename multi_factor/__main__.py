# -*- coding: utf-8 -*-
"""CLI entry point for multi-factor pipeline."""
import argparse
import json
import sys

from multi_factor.pipeline import MultiFactorPipeline


def main():
    parser = argparse.ArgumentParser(description="Multi-factor stock selection pipeline")
    parser.add_argument("--parquet", default="data/cache/daily_full_factors.parquet",
                        help="Path to parquet data file")
    parser.add_argument("--factors", nargs="+", default=None,
                        help="Factor column names to use (default: auto-detect)")
    parser.add_argument("--no-ic-weights", action="store_true",
                        help="Use equal weights instead of IC-based weights")
    parser.add_argument("--ic-window", type=int, default=60,
                        help="Rolling window for IC weight calculation")
    parser.add_argument("--quantiles", type=int, default=5,
                        help="Number of quantile groups")
    parser.add_argument("--rebalance", default="W", choices=["D", "W", "M"],
                        help="Rebalance frequency: D=daily, W=weekly, M=monthly")
    parser.add_argument("--output", default=None,
                        help="Output JSON file path (default: stdout)")

    args = parser.parse_args()

    pipeline = MultiFactorPipeline(
        n_quantiles=args.quantiles,
        rebalance_freq=args.rebalance,
    )

    result = pipeline.run(
        parquet_path=args.parquet,
        factor_cols=args.factors,
        use_ic_weights=not args.no_ic_weights,
        ic_window=args.ic_window,
    )

    # Prepare output (remove non-serializable items)
    output = {
        "weights": result["weights"],
        "data_info": result["data_info"],
        "report": result["report"],
    }

    # Print or save
    output_str = json.dumps(output, indent=2, ensure_ascii=False, default=str)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output_str)
        print(f"Report saved to {args.output}")
    else:
        print(output_str)


if __name__ == "__main__":
    main()
