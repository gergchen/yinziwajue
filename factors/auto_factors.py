# -*- coding: utf-8 -*-
"""
auto_factors.py - 自动因子包装器
============================================================
把 gplearn 生成的表达式字符串包装成 Factor 子类，
自动注册到全局因子注册表。
"""
import re
import numpy as np
import pandas as pd
from .base import Factor, register_factor


class AutoFactor(Factor):
    """Dynamic Factor subclass generated from a gplearn expression."""

    def __init__(self, name, expression, feature_map=None):
        self.name = name
        self.description = f"Auto-generated: {expression}"
        self.expression = expression
        self._feature_map = feature_map or {
            'open': 'open', 'high': 'high', 'low': 'low',
            'close': 'close', 'vol': 'vol', 'amount': 'amount',
            'returns': 'returns',
        }

    def compute(self, df):
        """Evaluate the gplearn expression on the DataFrame."""
        from gplearn import functions as gpl_func
        from factors.auto_generator import get_function_set
        import ast

        feature_names = list(self._feature_map.keys())
        feature_data = []
        for fname in feature_names:
            col = self._feature_map[fname]
            if col in df.columns:
                vals = df[col].values.astype(float)
                vals = np.where(np.isfinite(vals), vals, 0)
                feature_data.append(vals)
            else:
                feature_data.append(np.zeros(len(df)))

        X = np.column_stack(feature_data)

        try:
            # Parse and execute the expression
            result = _eval_expression(self.expression, X, feature_names)
            return pd.Series(result, index=df.index, name=self.name)
        except Exception as e:
            # Return zeros if expression fails
            return pd.Series(np.zeros(len(df)), index=df.index, name=self.name)


def _eval_expression(expr_str, X, feature_names):
    """
    Evaluate a gplearn expression string on feature matrix X.
    """
    from factors.auto_generator import (
        _ts_mean, _ts_std, _ts_delay, _ts_delta,
        _ts_rank, _ts_max, _ts_min, _safe_div,
    )

    # Map function names to implementations
    func_map = {
        'add': lambda a, b: a + b,
        'sub': lambda a, b: a - b,
        'mul': lambda a, b: a * b,
        'div': lambda a, b: np.where(np.abs(b) < 1e-8, 0, a / b),
        'ts_mean': _ts_mean,
        'ts_std': _ts_std,
        'ts_delay': _ts_delay,
        'ts_delta': _ts_delta,
        'ts_rank': _ts_rank,
        'ts_max': _ts_max,
        'ts_min': _ts_min,
        'safe_div': _safe_div,
    }

    # Map feature names to X columns
    feat_map = {name: X[:, i] for i, name in enumerate(feature_names)}

    # Simple recursive descent parser for gplearn expressions
    # Format: "func(arg1, arg2)" or "X0" (feature) or numeric constant
    tokens = _tokenize(expr_str)
    result, _ = _parse_expr(tokens, 0, func_map, feat_map)
    return result


def _tokenize(expr):
    """Tokenize a gplearn expression string."""
    tokens = []
    i = 0
    while i < len(expr):
        if expr[i] in '(),':
            tokens.append(expr[i])
            i += 1
        elif expr[i].isspace():
            i += 1
        elif expr[i] == 'X':
            # Feature reference: X0, X1, ...
            j = i + 1
            while j < len(expr) and expr[j].isdigit():
                j += 1
            tokens.append(expr[i:j])
            i = j
        elif expr[i].isdigit() or expr[i] == '-':
            # Numeric constant
            j = i
            if expr[j] == '-':
                j += 1
            while j < len(expr) and (expr[j].isdigit() or expr[j] == '.'):
                j += 1
            tokens.append(expr[i:j])
            i = j
        elif expr[i].isalpha() or expr[i] == '_':
            # Function name
            j = i
            while j < len(expr) and (expr[j].isalnum() or expr[j] == '_'):
                j += 1
            tokens.append(expr[i:j])
            i = j
        else:
            i += 1
    return tokens


def _parse_expr(tokens, pos, func_map, feat_map):
    """Recursive descent parser for gplearn expressions."""
    if pos >= len(tokens):
        return np.zeros(1), pos

    token = tokens[pos]

    # Feature reference
    if token.startswith('X'):
        idx = int(token[1:])
        if idx < len(list(feat_map.values())):
            return list(feat_map.values())[idx].copy(), pos + 1
        return np.zeros(1), pos + 1

    # Numeric constant
    try:
        val = float(token)
        return np.full(1, val), pos + 1
    except ValueError:
        pass

    # Function call: func(arg1, arg2, ...)
    if token in func_map and pos + 1 < len(tokens) and tokens[pos + 1] == '(':
        func = func_map[token]
        pos += 2  # skip func and (
        args = []
        while pos < len(tokens) and tokens[pos] != ')':
            if tokens[pos] == ',':
                pos += 1
                continue
            arg, pos = _parse_expr(tokens, pos, func_map, feat_map)
            args.append(arg)
        pos += 1  # skip )

        # Execute function
        try:
            if len(args) == 1:
                result = func(args[0])
            elif len(args) == 2:
                # Handle scalar second arg (window/period)
                if args[1].size == 1:
                    result = func(args[0], float(args[1][0]))
                else:
                    result = func(args[0], args[1])
            else:
                result = func(*args)
        except Exception:
            result = np.zeros_like(args[0]) if args else np.zeros(1)

        return result, pos

    # Unknown token, skip
    return np.zeros(1), pos + 1


def wrap_expression(name, expression, feature_map=None):
    """
    Wrap a gplearn expression string into a Factor instance.

    Parameters
    ----------
    name : str
        Factor name (must be unique in registry)
    expression : str
        gplearn expression string, e.g. "add(ts_mean(X3, 10), X4)"
    feature_map : dict, optional
        Mapping from feature names to DataFrame column names

    Returns
    -------
    AutoFactor instance
    """
    factor = AutoFactor(name, expression, feature_map)
    return factor
