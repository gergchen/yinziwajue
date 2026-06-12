"""components/tables.py — Styled dataframe components (A-stock red=gain)."""

import streamlit as st
import pandas as pd
from dashboard.theme import COLORS


def styled_dataframe(
    df: pd.DataFrame,
    column_config: dict = None,
    hide_index: bool = True,
    use_container_width: bool = True,
    height: int = None,
):
    """Display a styled dataframe with optional column config."""
    kwargs = dict(
        use_container_width=use_container_width,
        hide_index=hide_index,
    )
    if column_config:
        kwargs["column_config"] = column_config
    if height:
        kwargs["height"] = height
    st.dataframe(df, **kwargs)


def pnl_dataframe(df: pd.DataFrame, pnl_col: str = "盈亏", pnl_pct_col: str = None):
    """Display a dataframe with PnL-colored values."""
    config = {}
    if pnl_col in df.columns:
        config[pnl_col] = st.column_config.NumberColumn(format="%+,.0f")
    if pnl_pct_col and pnl_pct_col in df.columns:
        config[pnl_pct_col] = st.column_config.NumberColumn(format="%+.2f%%")
    styled_dataframe(df, column_config=config if config else None)


def metric_table(items: list):
    """Display a compact metric list."""
    for item in items:
        st.metric(
            label=item["label"],
            value=item["value"],
            delta=item.get("delta"),
        )