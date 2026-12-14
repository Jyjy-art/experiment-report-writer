#!/usr/bin/env python3
"""Audit experimental tabular data and produce reproducible summaries and plots."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

try:
    from scipy import stats
except ImportError:  # pragma: no cover - reported in output
    stats = None

try:
    os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "experiment-report-matplotlib"))
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # pragma: no cover - reported in output
    plt = None


def finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def rounded(value: Any, digits: int = 6) -> float | None:
    number = finite(value)
    return round(number, digits) if number is not None else None


def read_table(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix in {".csv", ".txt"}:
        for encoding in ("utf-8-sig", "utf-8", "gb18030"):
            try:
                return pd.read_csv(path, encoding=encoding)
            except UnicodeDecodeError:
                continue
        return pd.read_csv(path)
    if suffix == ".tsv":
        return pd.read_csv(path, sep="\t")
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(path)
    raise ValueError(f"Unsupported data format: {path.suffix}")


def safe_name(text: str) -> str:
    name = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", str(text)).strip("_")
    return name[:80] or "figure"


def format_p(value: float | None) -> str:
    if value is None:
        return "NA"
    return "<0.001" if value < 0.001 else f"{value:.3f}"


def descriptives(frame: pd.DataFrame, columns: list[str], group_col: str | None) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    groups = [("总体", frame)] if not group_col else list(frame.groupby(group_col, dropna=False, sort=False))
    for group, subset in groups:
        for column in columns:
            values = pd.to_numeric(subset[column], errors="coerce").dropna()
            rows.append(
                {
                    "group": str(group),
                    "variable": column,
                    "n": int(values.size),
                    "mean": rounded(values.mean()),
                    "median": rounded(values.median()),
                    "sd": rounded(values.std(ddof=1)) if values.size > 1 else None,
                    "se": rounded(values.std(ddof=1) / math.sqrt(values.size)) if values.size > 1 else None,
                    "min": rounded(values.min()),
                    "max": rounded(values.max()),
                }
            )
    return pd.DataFrame(rows)


def effect_size_independent(a: np.ndarray, b: np.ndarray) -> float | None:
    if a.size < 2 or b.size < 2:
        return None
    pooled = math.sqrt(((a.size - 1) * np.var(a, ddof=1) + (b.size - 1) * np.var(b, ddof=1)) / (a.size + b.size - 2))
    return float((np.mean(b) - np.mean(a)) / pooled) if pooled else None


def effect_size_paired(diff: np.ndarray) -> float | None:
    if diff.size < 2:
        return None
    sd = np.std(diff, ddof=1)
    return float(np.mean(diff) / sd) if sd else None


def compare_two(
    frame: pd.DataFrame,
    column: str,
    group_col: str,
    pair_col: str | None,
    paired: bool,
) -> dict[str, Any]:
    groups = list(frame.groupby(group_col, dropna=False, sort=False))
    result: dict[str, Any] = {
        "variable": column,
        "design": "paired" if paired else "independent",
        "test": None,
        "statistic": None,
        "df": None,
        "p": None,
        "effect_size": None,
        "effect_size_name": None,
        "note": None,
    }
    if stats is None:
        result["note"] = "SciPy 不可用，未执行显著性检验。"
        return result
    if len(groups) != 2:
        result["note"] = "组数不是 2，未执行两组比较。"
        return result

    (group_a, frame_a), (group_b, frame_b) = groups
    result["groups"] = [str(group_a), str(group_b)]
    if paired:
        if not pair_col:
            result["note"] = "配对分析需要 --pair-col。"
            return result
        pairs = frame[[pair_col, group_col, column]].copy()
        pairs[column] = pd.to_numeric(pairs[column], errors="coerce")
        wide = pairs.pivot_table(index=pair_col, columns=group_col, values=column, aggfunc="first").dropna()
        if wide.shape[0] < 2:
            result["note"] = "有效配对数少于 2，未执行配对 t 检验。"
            return result
        a = wide.iloc[:, 0].to_numpy(dtype=float)
        b = wide.iloc[:, 1].to_numpy(dtype=float)
        test = stats.ttest_rel(b, a)
        result.update(
            {
                "test": "配对 t 检验",
                "statistic": rounded(test.statistic),
                "df": int(a.size - 1),
                "p": rounded(test.pvalue),
                "effect_size": rounded(effect_size_paired(b - a)),
                "effect_size_name": "Cohen's d_z",
                "mean_difference": rounded(np.mean(b - a)),
                "n_pairs": int(a.size),
            }
        )
    else:
        a = pd.to_numeric(frame_a[column], errors="coerce").dropna().to_numpy(dtype=float)
        b = pd.to_numeric(frame_b[column], errors="coerce").dropna().to_numpy(dtype=float)
        if a.size < 2 or b.size < 2:
            result["note"] = "每组有效观测少于 2，未执行 Welch t 检验。"
            return result
        test = stats.ttest_ind(b, a, equal_var=False)
        denominator = (a.var(ddof=1) / a.size + b.var(ddof=1) / b.size) ** 2
        numerator = (a.var(ddof=1) / a.size) ** 2 / (a.size - 1) + (b.var(ddof=1) / b.size) ** 2 / (b.size - 1)
        df = denominator / numerator if numerator else float("nan")
        result.update(
            {
                "test": "独立样本 Welch t 检验",
                "statistic": rounded(test.statistic),
                "df": rounded(df, 3),
                "p": rounded(test.pvalue),
                "effect_size": rounded(effect_size_independent(a, b)),
                "effect_size_name": "Cohen's d",
                "mean_difference": rounded(np.mean(b) - np.mean(a)),
            }
        )
    return result


def compare_many(frame: pd.DataFrame, column: str, group_col: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "variable": column,
        "design": "independent",
        "test": None,
        "statistic": None,
        "df": None,
        "p": None,
        "effect_size": None,
        "effect_size_name": None,
        "note": None,
    }
    groups = []
    for _, subset in frame.groupby(group_col, dropna=False, sort=False):
        values = pd.to_numeric(subset[column], errors="coerce").dropna().to_numpy(dtype=float)
        if values.size:
            groups.append(values)
    if stats is None:
        result["note"] = "SciPy 不可用，未执行方差分析。"
    elif len(groups) < 2 or any(group.size < 2 for group in groups):
        result["note"] = "存在有效观测不足 2 的组，未执行方差分析。"
    else:
        test = stats.f_oneway(*groups)
        grand_mean = np.concatenate(groups).mean()
        ss_between = sum(group.size * (group.mean() - grand_mean) ** 2 for group in groups)
        ss_total = sum(((group - grand_mean) ** 2).sum() for group in groups)
        result.update(
            {
                "test": "单因素方差分析",
                "statistic": rounded(test.statistic),
                "df": [len(groups) - 1, sum(group.size for group in groups) - len(groups)],
                "p": rounded(test.pvalue),
                "effect_size": rounded(ss_between / ss_total) if ss_total else None,
                "effect_size_name": "η²",
            }
        )
    return result


def setup_matplotlib() -> bool:
    if plt is None:
        return False
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Arial Unicode MS", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    return True


def make_group_plot(
    frame: pd.DataFrame,
    column: str,
    group_col: str,
    output_path: Path,
) -> str | None:
    if not setup_matplotlib():
        return None
    plot_frame = frame[[group_col, column]].copy()
    plot_frame[column] = pd.to_numeric(plot_frame[column], errors="coerce")
    plot_frame = plot_frame.dropna(subset=[column])
    groups = list(plot_frame.groupby(group_col, dropna=False, sort=False))
    if not groups:
        return None

    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    labels = [str(group) for group, _ in groups]
    values = [subset[column].to_numpy(dtype=float) for _, subset in groups]
    ax.boxplot(values, tick_labels=labels, patch_artist=True, showfliers=True)
    rng = np.random.default_rng(42)
    for index, group_values in enumerate(values, start=1):
        jitter = rng.uniform(-0.12, 0.12, size=group_values.size)
        ax.scatter(index + jitter, group_values, s=18, alpha=0.7)
    ax.set_xlabel(group_col)
    ax.set_ylabel(column)
    ax.set_title(f"{column}（按 {group_col} 分组）")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(output_path, dpi=220, bbox_inches="tight")
    plt.close(fig)
    return f"{group_col}各组{column}分布（散点为个体观测值；箱体表示IQR和中位数；n分别为{', '.join(str(group.size) for group in values)}）"


def make_single_plot(frame: pd.DataFrame, column: str, output_path: Path) -> str | None:
    if not setup_matplotlib():
        return None
    values = pd.to_numeric(frame[column], errors="coerce").dropna().to_numpy(dtype=float)
    if not values.size:
        return None
    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    ax.hist(values, bins="auto", edgecolor="white", alpha=0.85)
    ax.set_xlabel(column)
    ax.set_ylabel("频数")
    ax.set_title(f"{column} distribution")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(output_path, dpi=220, bbox_inches="tight")
    plt.close(fig)
    return f"{column}的观测分布（n={values.size}）"


def build_summary(
    data_path: Path,
    frame: pd.DataFrame,
    numeric_columns: list[str],
    group_col: str | None,
    pair_col: str | None,
    paired: bool,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    audit_rows: list[dict[str, Any]] = []
    for column in frame.columns:
        series = frame[column]
        if column in numeric_columns:
            numeric = pd.to_numeric(series, errors="coerce")
            invalid = int(series.notna().sum() - numeric.notna().sum())
            q1, q3 = numeric.quantile([0.25, 0.75])
            iqr = q3 - q1
            outliers = int(((numeric < q1 - 1.5 * iqr) | (numeric > q3 + 1.5 * iqr)).sum()) if iqr else 0
        else:
            invalid = 0
            outliers = 0
        audit_rows.append(
            {
                "column": column,
                "dtype": str(series.dtype),
                "missing": int(series.isna().sum()),
                "invalid_numeric": invalid,
                "unique": int(series.nunique(dropna=True)),
                "iqr_outliers": outliers,
            }
        )

    desc = descriptives(frame, numeric_columns, group_col)
    comparisons: list[dict[str, Any]] = []
    if group_col:
        groups = list(frame[group_col].dropna().unique())
        for column in numeric_columns:
            if len(groups) == 2:
                comparisons.append(compare_two(frame, column, group_col, pair_col, paired))
            elif len(groups) > 2:
                comparisons.append(compare_many(frame, column, group_col))

    limitations: list[str] = []
    if stats is None:
        limitations.append("当前解释器没有 SciPy，未生成显著性检验。")
    if plt is None:
        limitations.append("当前解释器没有 Matplotlib，未生成图表。")
    if group_col is None:
        limitations.append("未指定 group_col，仅生成总体描述统计。")
    if paired and group_col and not pair_col:
        limitations.append("声明了配对设计但未提供 pair_col。")
    limitations.append("离群值仅按 IQR 规则标记，未自动删除；需结合原始记录确认。")
    limitations.append("脚本不会自动判断测量独立性、正态性和方差齐性是否满足。")

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_file": str(data_path.resolve()),
        "shape": {"rows": int(frame.shape[0]), "columns": int(frame.shape[1])},
        "group_column": group_col,
        "pair_column": pair_col,
        "paired": paired,
        "numeric_columns": numeric_columns,
        "combined_missing_cells": int(frame.isna().sum().sum()),
        "duplicate_rows": int(frame.duplicated().sum()),
        "audit": audit_rows,
        "descriptives": desc.to_dict(orient="records"),
        "comparisons": comparisons,
        "limitations": limitations,
        "figures": [],
    }
    return summary, audit_rows


def write_quality_check(summary: dict[str, Any], output_path: Path) -> None:
    column_lines = [
        "| 列名 | 类型 | 缺失 | 无法解析为数值 | 唯一值 | IQR 离群标记 |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for row in summary["audit"]:
        column_lines.append(
            f"| {row['column']} | {row['dtype']} | {row['missing']} | "
            f"{row['invalid_numeric']} | {row['unique']} | {row['iqr_outliers']} |"
        )
    lines = [
        "# 数据质量检查",
        "",
        f"- 数据行数：{summary['shape']['rows']}",
        f"- 数据列数：{summary['shape']['columns']}",
        f"- 缺失单元格：{summary['combined_missing_cells']}",
        f"- 完全重复行：{summary['duplicate_rows']}",
        f"- 分组列：{summary['group_column'] or '未指定'}",
        f"- 配对键：{summary['pair_column'] or '未指定'}",
        "",
        "## 列级审计",
        "",
        *column_lines,
        "",
        "## 必须人工确认",
        "",
        "- 核对每个变量的单位、仪器量程和有效数字。",
        "- 核对缺失值和离群值是否来自原始记录错误、重测或真实极端值；脚本没有删除任何观测。",
        "- 核对组别含义、样本独立性、配对关系和重复测量次数。",
        "- 在报告统计显著性前，确认检验与设计匹配并检查必要前提。",
        "",
        "## 脚本限制",
        "",
    ]
    lines.extend(f"- {item}" for item in summary["limitations"])
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="CSV, TSV, XLSX, or XLS data file")
    parser.add_argument("--out", type=Path, required=True, help="Output directory")
    parser.add_argument("--group-col", help="Column identifying experimental groups")
    parser.add_argument("--value-col", action="append", default=[], help="Numeric dependent variable; repeatable")
    parser.add_argument("--pair-col", help="Column identifying paired observations")
    parser.add_argument("--paired", action="store_true", help="Treat two groups as paired")
    args = parser.parse_args()

    frame = read_table(args.data)
    if frame.empty:
        raise SystemExit("Input data has no rows.")
    if args.group_col and args.group_col not in frame.columns:
        raise SystemExit(f"group column not found: {args.group_col}")
    if args.pair_col and args.pair_col not in frame.columns:
        raise SystemExit(f"pair column not found: {args.pair_col}")

    excluded = {column for column in (args.group_col, args.pair_col) if column}
    requested = args.value_col or [
        column for column in frame.columns if column not in excluded and pd.api.types.is_numeric_dtype(frame[column])
    ]
    missing = [column for column in requested if column not in frame.columns]
    if missing:
        raise SystemExit(f"value columns not found: {', '.join(missing)}")
    numeric_columns = [column for column in requested if column not in excluded]
    if not numeric_columns:
        raise SystemExit("No numeric variables selected. Pass --value-col or add numeric columns.")

    args.out.mkdir(parents=True, exist_ok=True)
    figure_dir = args.out / "figures"
    figure_dir.mkdir(parents=True, exist_ok=True)
    summary, audit_rows = build_summary(
        args.data,
        frame,
        numeric_columns,
        args.group_col,
        args.pair_col,
        args.paired,
    )

    for column in numeric_columns:
        figure_path = figure_dir / f"{safe_name(column)}.png"
        caption = (
            make_group_plot(frame, column, args.group_col, figure_path)
            if args.group_col
            else make_single_plot(frame, column, figure_path)
        )
        if caption and figure_path.exists():
            summary["figures"].append(
                {
                    "path": str(figure_path.relative_to(args.out)),
                    "variable": column,
                    "suggested_caption": caption,
                }
            )

    pd.DataFrame(audit_rows).to_csv(args.out / "data_audit.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(summary["descriptives"]).to_csv(args.out / "descriptives.csv", index=False, encoding="utf-8-sig")
    (args.out / "analysis_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    write_quality_check(summary, args.out / "quality_check.md")
    print(json.dumps({"output": str(args.out.resolve()), "figures": len(summary["figures"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
