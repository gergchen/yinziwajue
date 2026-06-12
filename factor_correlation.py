#!/usr/bin/env python3
"""Factor Correlation Analyzer
==============================
Usage:
    python factor_correlation.py              # full report
    python factor_correlation.py --drop 0.7   # drop threshold
    python factor_correlation.py --save        # save to reports/
    python factor_correlation.py --by-category # show correlation within each category

Computes pairwise Spearman correlation across all registered factors
and flags high-correlation pairs to prune redundant factors.
"""
import sys, argparse
from pathlib import Path
import pandas as pd, numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from data.loader import load_data
from factors.factory import list_factors, get_factor


def compute_all_factors(df):
    """Compute all registered factors via factory and return a dict of {name: Series}."""
    result = {}
    for name in list_factors():
        try:
            f = get_factor(name)
            result[name] = f.compute(df)
        except Exception as e:
            print(f"  [SKIP] {name}: {e}")
    return result


def analyze_correlation(factor_dict, df, threshold=0.7):
    """Compute pairwise Spearman correlation and flag high-correlation pairs."""
    last_date = df['trade_date'].max()
    latest = df[df['trade_date'] == last_date].copy()
    if latest.empty:
        print("  [ERROR] No data for latest date")
        return pd.DataFrame(), []

    factor_df = pd.DataFrame(index=latest.index)
    for name, series in factor_dict.items():
        if len(series) == len(df):
            factor_df[name] = series.loc[latest.index].values

    # Drop all-NaN or constant columns
    factor_df = factor_df.dropna(axis=1, how='all')
    factor_df = factor_df.loc[:, factor_df.nunique() > 1]

    # Compute Spearman correlation
    corr = factor_df.corr(method='spearman')

    # Find high-correlation pairs
    high_corr = []
    cols = corr.columns.tolist()
    for i in range(len(cols)):
        for j in range(i+1, len(cols)):
            c = corr.iloc[i, j]
            if abs(c) > threshold:
                high_corr.append((cols[i], cols[j], round(c, 4)))

    high_corr.sort(key=lambda x: abs(x[2]), reverse=True)
    return corr, high_corr


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--drop', type=float, default=0.7)
    parser.add_argument('--save', action='store_true')
    args = parser.parse_args()

    print('Loading data ...')
    df = load_data(use_cache=True)
    print(f'  {df["ts_code"].nunique()} stocks, latest: {df["trade_date"].max().date()}')

    print('Computing factors ...')
    factor_dict = compute_all_factors(df)
    print(f'  {len(factor_dict)} factors computed')

    print(f'Correlation analysis (threshold={args.drop}) ...')
    corr, high_corr = analyze_correlation(factor_dict, df, threshold=args.drop)

    print()
    print('=' * 70)
    print(f'  HIGH CORRELATION PAIRS (|r| > {args.drop})')
    print('=' * 70)
    if high_corr:
        print(f'  {"Factor A":<25} {"Factor B":<25} {"Spearman":>8}')
        print('  ' + '-' * 60)
        for a, b, c in high_corr:
            print(f'  {a:<25} {b:<25} {c:>8.4f}')
    else:
        print('  No pairs above threshold')

    # Recommendation: for each correlated pair, suggest keeping one
    print()
    print('=' * 70)
    print('  REDUNDANCY REPORT (candidates to drop)')
    print('=' * 70)

    if not high_corr:
        print('  None - factor pool is clean')
    else:
        dropped = set()
        from factors.factory import get_factor
        for a, b, c in high_corr:
            if a not in dropped and b not in dropped:
                # Suggest dropping the one with shorter description (less distinctive)
                try:
                    desc_a = get_factor(a).description if hasattr(get_factor(a), 'description') else ''
                except Exception:
                    desc_a = ''
                # Default: keep the first one (a), drop the second (b)
                # User should override based on IC values
                dropped.add(b)
                print(f'  CONSIDER DROPPING: {b:<25} (keep {a:<25}, corr={c:.4f})')

        remaining = len(factor_dict) - len(dropped)
        print()
        print(f'  Potential reduction: {len(factor_dict)} -> {remaining} factors')
        print(f'  NOTE: Final decision should be based on IC values, not just correlation.')

    # Category-level summary
    print()
    print('=' * 70)
    print('  CATEGORY INTERNAL CORRELATION (mean |r| within each category)')
    print('=' * 70)
    from generate_signal import _FACTOR_CATEGORY_MAP
    cat_map = _FACTOR_CATEGORY_MAP
    categories = set(cat_map.values())
    for cat in sorted(categories):
        cat_factors = [f for f in factor_dict if cat_map.get(f) == cat]
        if len(cat_factors) < 2:
            continue
        corr_vals = []
        for i in range(len(cat_factors)):
            for j in range(i+1, len(cat_factors)):
                if cat_factors[i] in corr.columns and cat_factors[j] in corr.columns:
                    corr_vals.append(abs(corr.loc[cat_factors[i], cat_factors[j]]))
        if corr_vals:
            mean_c = np.mean(corr_vals)
            n_high = sum(1 for v in corr_vals if v > args.drop)
            print(f'  {cat:<18} mean|r|={mean_c:.3f}  high_corr_pairs={n_high}  (factors={len(cat_factors)})')

    if args.save:
        out = Path('reports/factor_correlation.csv')
        corr.to_csv(out)
        print(f'\n  Saved: {out}')


if __name__ == '__main__':
    main()
