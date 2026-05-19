"""Compare mean HR minus resting (writes figures to ``data_analyse/artifacts/``, not GUI)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import ticker

_DATA_DIR = Path(__file__).resolve().parent / "data"
_ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"


def _save_figure_png(filename: str, *, dpi: int = 150) -> Path:
    """Persist the current figure under ``artifacts/`` as PNG and close it."""
    name = filename if filename.lower().endswith(".png") else f"{filename}.png"
    _ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    out = _ARTIFACTS_DIR / name
    plt.savefig(out, dpi=dpi, bbox_inches="tight")
    plt.close()
    return out




def _load_resting_participant_demographics(resting_csv: Path) -> pd.DataFrame:
    """Load resting CSV with participant id, resting HR, and age."""
    df = pd.read_csv(resting_csv)
    if "resting_hr" not in df.columns:
        raise ValueError(f"{resting_csv} missing 'resting_hr' (columns: {df.columns.tolist()})")
    if "subject_id" not in df.columns and "persona_id" not in df.columns:
        raise ValueError(
            f"{resting_csv} needs subject_id or persona_id (columns: {df.columns.tolist()})"
        )
    if "age" not in df.columns:
        raise ValueError(f"{resting_csv} missing 'age' (columns: {df.columns.tolist()})")
    return df


def _subject_resting_series(resting_df: pd.DataFrame) -> pd.Series:
    resting_df = resting_df.copy()
    if "resting_hr" not in resting_df.columns:
        raise ValueError(
            "Resting CSV must include resting_hr (found {!r}).".format(
                resting_df.columns.tolist()
            )
        )
    if "subject_id" in resting_df.columns:
        id_col = "subject_id"
    elif "persona_id" in resting_df.columns:
        id_col = "persona_id"
    else:
        raise ValueError(
            "Resting CSV must include subject_id or persona_id "
            "(found {!r}).".format(resting_df.columns.tolist())
        )
    return resting_df.set_index(id_col)["resting_hr"]


def _participant_traces_columns(timeseries_df: pd.DataFrame) -> list[str]:
    subject_cols = [c for c in timeseries_df.columns if c.startswith("subject_")]
    if subject_cols:
        return subject_cols
    persona_cols = [c for c in timeseries_df.columns if c.startswith("persona_")]
    return persona_cols


def _participant_id_from_column(col: str) -> int:
    if col.startswith("subject_"):
        return int(col.removeprefix("subject_"))
    if col.startswith("persona_"):
        return int(col.removeprefix("persona_"))
    raise ValueError(f"Not a subject_* / persona_* column: {col!r}")


def _mean_delta_hr_by_time(
    timeseries_df: pd.DataFrame,
    resting_by_participant: pd.Series,
) -> tuple[pd.Series, pd.Series]:
    time_col = timeseries_df["time_seconds"]

    trace_cols = _participant_traces_columns(timeseries_df)
    if not trace_cols:
        raise ValueError(
            "Timeseries CSV missing subject_* or persona_* columns (found {!r}).".format(
                timeseries_df.columns.tolist()
            )
        )

    deltas: dict[str, pd.Series] = {}
    for col in trace_cols:
        pid = _participant_id_from_column(col)
        if pid not in resting_by_participant.index:
            raise KeyError(
                f"No resting_hr row for participant id={pid} (column {col!r})."
            )
        deltas[col] = timeseries_df[col] - resting_by_participant.loc[pid]

    mean_delta = pd.DataFrame(deltas).mean(axis=1)
    return time_col, mean_delta


def _resting_participant_id_column(resting_df: pd.DataFrame) -> str:
    if "subject_id" in resting_df.columns:
        return "subject_id"
    if "persona_id" in resting_df.columns:
        return "persona_id"
    raise ValueError(
        "Need subject_id or persona_id in resting sheet (columns: {!r}).".format(
            resting_df.columns.tolist()
        )
    )


def _stress_scores_for_sequence(
    timeseries_df: pd.DataFrame,
    resting_by_participant: pd.Series,
) -> pd.Series:
    """Per participant: (1/N) Σᵢ (HRᵢ − HR_rest), i.e. temporal mean of HR − resting."""
    trace_cols = _participant_traces_columns(timeseries_df)
    if not trace_cols:
        raise ValueError(
            "Timeseries missing subject_* / persona_* (found {!r}).".format(
                timeseries_df.columns.tolist()
            )
        )
    scores: dict[int, float] = {}
    for col in trace_cols:
        pid = _participant_id_from_column(col)
        if pid not in resting_by_participant.index:
            raise KeyError(f"No resting_hr for participant id={pid} ({col!r})")
        series = timeseries_df[col].astype(float) - resting_by_participant.loc[pid]
        scores[pid] = float(series.mean())
    return pd.Series(scores, dtype=float)


def export_scored_resting_csvs(
    data_dir: Path | str,
    *,
    num_sequences: int = 4,
    group_suffixes: tuple[str, str] = ("a", "b"),
) -> tuple[Path, Path]:
    """Append ``stress_score_sequence_1`` … columns; write ``hr_resting_group_*_scored.csv``."""
    root = Path(data_dir)
    written: list[Path] = []
    for suffix in group_suffixes:
        src = root / f"hr_resting_group_{suffix}.csv"
        if not src.is_file():
            raise FileNotFoundError(src)
        resting_df = pd.read_csv(src)
        id_col = _resting_participant_id_column(resting_df)
        resting_ser = _subject_resting_series(resting_df)

        out_df = resting_df.copy()
        for seq in range(1, num_sequences + 1):
            ts_path = root / f"hr_timeseries_group_{suffix}_sequence_{seq}.csv"
            if not ts_path.is_file():
                raise FileNotFoundError(ts_path)
            ts_df = pd.read_csv(ts_path)
            scores_ser = _stress_scores_for_sequence(ts_df, resting_ser)
            score_col = f"stress_score_sequence_{seq}"
            mapped = out_df[id_col].map(scores_ser)
            if mapped.isna().any():
                missed = out_df.loc[mapped.isna(), id_col].tolist()
                raise KeyError(f"{ts_path}: missing score mapping for participant id(s): {missed}")
            out_df[score_col] = mapped

        dst = root / f"hr_resting_group_{suffix}_scored.csv"
        out_df.to_csv(dst, index=False)
        written.append(dst)

    return written[0], written[1]


def export_stress_score_descriptive_statistics_markdown(
    scored_resting_group_a_path: Path | str,
    scored_resting_group_b_path: Path | str,
    *,
    output_path: Path | str | None = None,
    num_sequences: int = 4,
    sequence_labels: Sequence[str] | None = None,
    group_labels: tuple[str, str] = ("Group A", "Group B"),
) -> Path:
    """Build a data-summary markdown (means + SD per stimulus/group), **print** it, save to disk.

    **M** = cohort mean stress score across participants; **SD** = sample SD within group (`ddof=1`).
    """
    path_a = Path(scored_resting_group_a_path)
    path_b = Path(scored_resting_group_b_path)
    df_a = pd.read_csv(path_a)
    df_b = pd.read_csv(path_b)

    score_cols = [f"stress_score_sequence_{i}" for i in range(1, num_sequences + 1)]
    for df, lbl in ((df_a, path_a), (df_b, path_b)):
        miss = [c for c in score_cols if c not in df.columns]
        if miss:
            raise ValueError(f"{lbl} missing columns: {miss}")

    means_a = [float(df_a[c].mean()) for c in score_cols]
    means_b = [float(df_b[c].mean()) for c in score_cols]
    stds_a = [float(df_a[c].std(ddof=1)) for c in score_cols]
    stds_b = [float(df_b[c].std(ddof=1)) for c in score_cols]

    if sequence_labels is None:
        labels = [f"Sequence {i}" for i in range(1, num_sequences + 1)]
    else:
        labels = list(sequence_labels)

    if len(labels) != num_sequences:
        raise ValueError(f"Expected {num_sequences} sequence_labels, got {len(labels)}")

    lg_a, lg_b = group_labels
    lg_a_esc = lg_a.replace("|", "\\|")
    lg_b_esc = lg_b.replace("|", "\\|")

    lines: list[str] = [
        "# Stress score — descriptive statistics",
        "",
        "Stress scores are cohort-level summaries exported as `stress_score_sequence_*` "
        "(per participant: temporal mean of HR − resting HR for that stimulus). "
        "**M** denotes the cohort mean; **SD** is the sample standard deviation across participants "
        "within each group (`pandas.std(ddof=1)`).",
        "",
        "## Summary table",
        "",
        "| Seq | Stimulus | "
        f"M ({lg_a_esc}) | SD ({lg_a_esc}) | "
        f"M ({lg_b_esc}) | SD ({lg_b_esc}) |",
        "| :---: | :--- | ---: | ---: | ---: | ---: |",
    ]
    for seq_n, lab, ma, sa, mb, sb in zip(
        range(1, num_sequences + 1),
        labels,
        means_a,
        stds_a,
        means_b,
        stds_b,
        strict=True,
    ):
        safe = str(lab).replace("|", "\\|")
        lines.append(f"| {seq_n} | {safe} | {ma:.4f} | {sa:.4f} | {mb:.4f} | {sb:.4f} |")
    lines += [
        "",
        "## Alternate format (compact narrative style)",
        "",
    ]
    for lab, ma, sa, mb, sb in zip(labels, means_a, stds_a, means_b, stds_b, strict=True):
        safe = str(lab).strip()
        lines.append(f"**{safe}**")
        lines.append(f"{lg_a}: M = {ma:.4f}, SD = {sa:.4f}")
        lines.append(f"{lg_b}: M = {mb:.4f}, SD = {sb:.4f}")
        lines.append("")

    lines += [
        "---",
        "For wording templates (interpretation, consistency, edge cases), see **`REPORTING_GUIDE_STRESS_SCORE.md`** alongside this repo.",
        "",
    ]

    text = "\n".join(lines)

    dst = Path(output_path) if output_path is not None else _ARTIFACTS_DIR / "stress_score_descriptive_statistics.md"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(text, encoding="utf-8")
    print(text)
    return dst


def plot_average_stress_score_by_sequence_bar(
    scored_resting_group_a_path: Path | str,
    scored_resting_group_b_path: Path | str,
    *,
    artifact_filename: str = "stress_score_by_sequence.png",
    num_sequences: int = 4,
    sequence_labels: Sequence[str] | None = None,
    title: str = "Mean stress score by sequence (Group A vs Group B)",
    y_axis_label: str = "Mean stress score",
) -> Path:
    """Grouped bar chart: cohort mean stress score per sequence for each group.

    ``title`` is passed to ``Axes.set_title``. After computing means, prints
    **Group A − Group B** stress score differences for each sequence to stdout.

    Saves a PNG under ``data_analyse/artifacts/``; cohort means are annotated on each bar (**%.2f**).
    """
    path_a = Path(scored_resting_group_a_path)
    path_b = Path(scored_resting_group_b_path)
    df_a = pd.read_csv(path_a)
    df_b = pd.read_csv(path_b)

    score_cols = [f"stress_score_sequence_{i}" for i in range(1, num_sequences + 1)]
    for df, lbl in ((df_a, path_a), (df_b, path_b)):
        miss = [c for c in score_cols if c not in df.columns]
        if miss:
            raise ValueError(f"{lbl} missing columns: {miss}")

    means_a = [float(df_a[c].mean()) for c in score_cols]
    means_b = [float(df_b[c].mean()) for c in score_cols]

    if sequence_labels is None:
        labels = [f"Sequence {i}" for i in range(1, num_sequences + 1)]
    else:
        labels = list(sequence_labels)

    if len(labels) != num_sequences:
        raise ValueError(f"Expected {num_sequences} sequence_labels, got {len(labels)}")

    for i, lab in enumerate(labels):
        diff_ab = means_a[i] - means_b[i]
        print(
            f"Stress score difference (Group A − Group B), sequence {i + 1} ({lab}): "
            f"{diff_ab:+.4f}  (mean A={means_a[i]:.4f}, mean B={means_b[i]:.4f})"
        )

    x = np.arange(num_sequences, dtype=float)
    bar_w = 0.38
    _, ax = plt.subplots(figsize=(10, 5.5))
    bars_a = ax.bar(
        x - bar_w / 2,
        means_a,
        bar_w,
        label="Group A",
        color="#1f77b4",
        edgecolor="k",
        linewidth=0.6,
    )
    bars_b = ax.bar(
        x + bar_w / 2,
        means_b,
        bar_w,
        label="Group B",
        color="#ff7f0e",
        edgecolor="k",
        linewidth=0.6,
    )
    ax.bar_label(bars_a, fmt="%.2f", fontsize=9, padding=3)
    ax.bar_label(bars_b, fmt="%.2f", fontsize=9, padding=3)
    ax.axhline(0.0, color="k", linestyle=":", linewidth=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=15, ha="right")
    ax.set_ylabel(y_axis_label)
    ax.set_title(title)
    ax.legend()
    ax.grid(True, axis="y", alpha=0.3)
    plt.tight_layout()
    return _save_figure_png(artifact_filename)


def plot_mean_stress_score_difference_by_sequence_bar(
    scored_resting_group_a_path: Path | str,
    scored_resting_group_b_path: Path | str,
    *,
    artifact_filename: str = "stress_score_difference_by_sequence.png",
    num_sequences: int = 4,
    sequence_labels: Sequence[str] | None = None,
    title: str = "Absolute cohort mean gap in stress score by stimulus",
    y_axis_label: str = "|Mean Group A − Mean Group B| (cohort)",
) -> Path:
    """One bar per stimulus: absolute cohort separation ``|mean(A) − mean(B)|``."""

    path_a = Path(scored_resting_group_a_path)
    path_b = Path(scored_resting_group_b_path)
    df_a = pd.read_csv(path_a)
    df_b = pd.read_csv(path_b)

    score_cols = [f"stress_score_sequence_{i}" for i in range(1, num_sequences + 1)]
    for df, lbl in ((df_a, path_a), (df_b, path_b)):
        miss = [c for c in score_cols if c not in df.columns]
        if miss:
            raise ValueError(f"{lbl} missing columns: {miss}")

    means_a = [float(df_a[c].mean()) for c in score_cols]
    means_b = [float(df_b[c].mean()) for c in score_cols]
    abs_deltas = [abs(means_a[i] - means_b[i]) for i in range(num_sequences)]

    if sequence_labels is None:
        labels = [f"Sequence {i}" for i in range(1, num_sequences + 1)]
    else:
        labels = list(sequence_labels)

    if len(labels) != num_sequences:
        raise ValueError(f"Expected {num_sequences} sequence_labels, got {len(labels)}")

    bar_colour = "#5a6985"

    x = np.arange(num_sequences, dtype=float)
    bar_w = 0.55
    _, ax = plt.subplots(figsize=(10, 5.5))
    bars = ax.bar(x, abs_deltas, bar_w, color=bar_colour, edgecolor="k", linewidth=0.6)
    ax.bar_label(bars, fmt="%.2f", fontsize=9, padding=3)
    ax.axhline(0.0, color="k", linestyle="-", linewidth=1.0)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=15, ha="right")
    ax.set_ylabel(y_axis_label)
    ax.set_title(title)
    ax.grid(True, axis="y", alpha=0.3)
    plt.tight_layout()
    return _save_figure_png(artifact_filename)


def plot_stress_score_std_between_groups(
    scored_resting_group_a_path: Path | str,
    scored_resting_group_b_path: Path | str,
    *,
    artifact_filename: str = "stress_score_std_between_groups.png",
    num_sequences: int = 4,
    sequence_labels: Sequence[str] | None = None,
    title: str = "Within-group spread of stress score (sample SD across subjects)",
    y_axis_label: str = "Standard deviation (stress score)",
) -> Path:
    """Grouped bars: sample SD of stress scores across subjects (``pandas.std(ddof=1)``)."""

    path_a = Path(scored_resting_group_a_path)
    path_b = Path(scored_resting_group_b_path)
    df_a = pd.read_csv(path_a)
    df_b = pd.read_csv(path_b)

    score_cols = [f"stress_score_sequence_{i}" for i in range(1, num_sequences + 1)]
    for df, lbl in ((df_a, path_a), (df_b, path_b)):
        miss = [c for c in score_cols if c not in df.columns]
        if miss:
            raise ValueError(f"{lbl} missing columns: {miss}")

    stds_a = [float(df_a[c].std(ddof=1)) for c in score_cols]
    stds_b = [float(df_b[c].std(ddof=1)) for c in score_cols]

    if sequence_labels is None:
        labels = [f"Sequence {i}" for i in range(1, num_sequences + 1)]
    else:
        labels = list(sequence_labels)

    if len(labels) != num_sequences:
        raise ValueError(f"Expected {num_sequences} sequence_labels, got {len(labels)}")

    x = np.arange(num_sequences, dtype=float)
    bar_w = 0.38
    blues, oranges = "#1f77b4", "#ff7f0e"

    _, ax = plt.subplots(figsize=(10, 5.5))
    bars_a = ax.bar(
        x - bar_w / 2,
        stds_a,
        bar_w,
        label="Group A",
        color=blues,
        edgecolor="k",
        linewidth=0.6,
    )
    bars_b = ax.bar(
        x + bar_w / 2,
        stds_b,
        bar_w,
        label="Group B",
        color=oranges,
        edgecolor="k",
        linewidth=0.6,
    )
    ax.bar_label(bars_a, fmt="%.2f", fontsize=9, padding=3)
    ax.bar_label(bars_b, fmt="%.2f", fontsize=9, padding=3)
    ax.axhline(0.0, color="k", linestyle=":", linewidth=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=15, ha="right")
    ax.set_ylabel(y_axis_label)
    ax.set_title(title)
    ax.legend(loc="upper right")
    ax.grid(True, axis="y", alpha=0.3)
    plt.tight_layout()
    return _save_figure_png(artifact_filename)


def plot_hr_minus_resting_by_group(
    timeseries_group_a_path: Path | str,
    timeseries_group_b_path: Path | str,
    title: str,
    *,
    artifact_filename: str,
    resting_group_a_path: Path | str | None = None,
    resting_group_b_path: Path | str | None = None,
) -> Path:
    """Load two group timeseries + resting CSVs; plot mean HR − resting HR over time.

    ``resting_group_*_path``: if omitted, uses ``hr_resting_group_a.csv`` / ``hr_resting_group_b.csv``
    in the same directory as the corresponding timeseries file.

    Saves ``artifact_filename`` as PNG under ``data_analyse/artifacts/``.
    """
    ts_a = Path(timeseries_group_a_path)
    ts_b = Path(timeseries_group_b_path)

    resting_a_csv = Path(resting_group_a_path) if resting_group_a_path is not None else ts_a.parent / "hr_resting_group_a.csv"
    resting_b_csv = Path(resting_group_b_path) if resting_group_b_path is not None else ts_b.parent / "hr_resting_group_b.csv"

    resting_a = _subject_resting_series(pd.read_csv(resting_a_csv))
    resting_b = _subject_resting_series(pd.read_csv(resting_b_csv))

    df_a = pd.read_csv(ts_a)
    df_b = pd.read_csv(ts_b)

    t_a, delta_a = _mean_delta_hr_by_time(df_a, resting_a)
    t_b, delta_b = _mean_delta_hr_by_time(df_b, resting_b)

    plt.figure(figsize=(10, 5))
    plt.plot(t_a, delta_a, label="Group A (mean Heart Rate - Resting Heart Rate)")
    plt.plot(t_b, delta_b, label="Group B (mean Heart Rate - Resting Heart Rate)")
    plt.xlabel("Time (s)")
    plt.ylabel("Heart Rate - Resting Heart Rate (BPM)")
    plt.title(title)
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.axhline(0.0, color="k", linestyle=":", linewidth=0.8)
    plt.tight_layout()
    return _save_figure_png(artifact_filename)


def _population_pyramid_figure(
    bins_edges: np.ndarray,
    counts_a: np.ndarray,
    counts_b: np.ndarray,
    *,
    artifact_filename: str,
    title: str,
    y_axis_label: str,
    y_tick_labels: list[str] | None = None,
) -> Path:
    """Horizontal pyramid: Group A counts extend left (negative x), Group B extend right."""
    heights_arr = np.diff(bins_edges).astype(float)
    centers = (bins_edges[:-1] + bins_edges[1:]) / 2.0
    bar_height = heights_arr * 0.88

    max_c = float(max(counts_a.max(initial=0.0), counts_b.max(initial=0.0)))

    n_bins = len(centers)
    fig_height = float(max(4.0, 2.8 + min(n_bins, 35) * 0.38))

    _, ax = plt.subplots(figsize=(10, fig_height))
    blues, oranges = "#1f77b4", "#ff7f0e"

    ax.barh(
        centers,
        -counts_a.astype(float),
        height=bar_height,
        align="center",
        color=blues,
        edgecolor="k",
        linewidth=0.5,
        label="Group A (left)",
    )
    ax.barh(
        centers,
        counts_b.astype(float),
        height=bar_height,
        align="center",
        color=oranges,
        edgecolor="k",
        linewidth=0.5,
        label="Group B (right)",
    )

    ax.axvline(0.0, color="k", linewidth=1.1)
    ax.set_title(title)
    ax.set_xlabel("Count (← Group A | Group B →)")
    ax.set_ylabel(y_axis_label)
    x_max = max(max_c * 1.15 + 1e-6, 1.0)
    ax.set_xlim(-x_max, x_max)
    ax.set_ylim(float(bins_edges[0]), float(bins_edges[-1]))

    def _tick_abs_count(val: float, _: int) -> str:
        return str(int(round(abs(val))))

    ax.xaxis.set_major_formatter(ticker.FuncFormatter(_tick_abs_count))
    ax.grid(True, axis="x", alpha=0.3)
    ax.legend(loc="upper right")

    _centers = np.asarray(centers, dtype=float)
    if y_tick_labels is not None:
        ax.set_yticks(_centers)
        ax.set_yticklabels(y_tick_labels, fontsize=8)
    else:
        ax.set_yticks(_centers)
        ax.tick_params(axis="y", labelsize=8)

    plt.tight_layout()
    return _save_figure_png(artifact_filename)


def plot_participant_pyramids_by_group(
    resting_group_a_path: Path | str,
    resting_group_b_path: Path | str,
    *,
    age_title: str = "Participant age distribution",
    resting_hr_title: str = "Resting heart rate distribution",
    artifact_age_png: str = "participant_age_pyramid.png",
    artifact_resting_hr_png: str = "participant_resting_hr_pyramid.png",
) -> tuple[Path, Path]:
    """Population pyramids by age then resting HR (Group A left, Group B right).

    Saves two PNG files under ``data_analyse/artifacts/``.
    """
    path_a = Path(resting_group_a_path)
    path_b = Path(resting_group_b_path)

    df_a = _load_resting_participant_demographics(path_a)
    df_b = _load_resting_participant_demographics(path_b)

    ages_a = df_a["age"].astype(float).to_numpy()
    ages_b = df_b["age"].astype(float).to_numpy()
    hr_a = df_a["resting_hr"].astype(float).to_numpy()
    hr_b = df_b["resting_hr"].astype(float).to_numpy()

    age_lo = int(min(ages_a.min(), ages_b.min()))
    age_hi = int(max(ages_a.max(), ages_b.max()))
    age_edges = np.arange(age_lo - 0.5, age_hi + 1.5 + 1e-12, 1.0)

    counts_age_a, _ = np.histogram(ages_a, bins=age_edges)
    counts_age_b, _ = np.histogram(ages_b, bins=age_edges)

    age_centers_for_ticks = (age_edges[:-1] + age_edges[1:]) / 2.0
    age_tick_labels = [str(int(round(c))) for c in age_centers_for_ticks]

    pa = _population_pyramid_figure(
        age_edges,
        counts_age_a,
        counts_age_b,
        artifact_filename=artifact_age_png,
        title=age_title,
        y_axis_label="Age (years)",
        y_tick_labels=age_tick_labels,
    )

    hr_lo = float(min(hr_a.min(), hr_b.min()))
    hr_hi = float(max(hr_a.max(), hr_b.max()))
    hr_edges = np.linspace(hr_lo - 2.0, hr_hi + 2.0, num=13)

    counts_hr_a, _ = np.histogram(hr_a, bins=hr_edges)
    counts_hr_b, _ = np.histogram(hr_b, bins=hr_edges)

    hr_tick_labels = [
        f"{hr_edges[i]:.0f}-{hr_edges[i + 1]:.0f}" for i in range(len(hr_edges) - 1)
    ]

    pr = _population_pyramid_figure(
        hr_edges,
        counts_hr_a,
        counts_hr_b,
        artifact_filename=artifact_resting_hr_png,
        title=resting_hr_title,
        y_axis_label="Resting heart rate bin (BPM)",
        y_tick_labels=hr_tick_labels,
    )

    return pa, pr


# Previous name retained for callers that referenced histogram charts.
plot_participant_histograms_by_group = plot_participant_pyramids_by_group


_STRESS_BAR_SEQ_LABELS = [
    "Stimulus 1 — Parked truck blocking lane",
    "Stimulus 2 — Traffic controller stopping vehicle",
    "Stimulus 3 — Truck reversing out of driveway",
    "Stimulus 4 — Standard drive / no hazards",
]


_STRESS_SUMMARY_GROUP_LABELS = (
    "Visible controls",
    "No controls",
)


def main() -> None:
    export_scored_resting_csvs(_DATA_DIR)
    export_stress_score_descriptive_statistics_markdown(
        _DATA_DIR / "hr_resting_group_a_scored.csv",
        _DATA_DIR / "hr_resting_group_b_scored.csv",
        sequence_labels=_STRESS_BAR_SEQ_LABELS,
        group_labels=_STRESS_SUMMARY_GROUP_LABELS,
    )

    plot_hr_minus_resting_by_group(
        _DATA_DIR / "hr_timeseries_group_a_sequence_1.csv",
        _DATA_DIR / "hr_timeseries_group_b_sequence_1.csv",
        title="Stimulus 1 - Parked Truck Blocking Lane",
        artifact_filename="stimulus_01_hr_minus_resting.png",
    )
    plot_hr_minus_resting_by_group(
        _DATA_DIR / "hr_timeseries_group_a_sequence_2.csv",
        _DATA_DIR / "hr_timeseries_group_b_sequence_2.csv",
        title="Stimulus 2 - Traffic Controller Stopping Vehicle",
        artifact_filename="stimulus_02_hr_minus_resting.png",
    )
    plot_hr_minus_resting_by_group(
        _DATA_DIR / "hr_timeseries_group_a_sequence_3.csv",
        _DATA_DIR / "hr_timeseries_group_b_sequence_3.csv",
        title="Stimulus 3 - Truck Reversing out of Driveway",
        artifact_filename="stimulus_03_hr_minus_resting.png",
    )
    plot_hr_minus_resting_by_group(
        _DATA_DIR / "hr_timeseries_group_a_sequence_4.csv",
        _DATA_DIR / "hr_timeseries_group_b_sequence_4.csv",
        title="Stimulus 4 - Standard Drive / No Hazards",
        artifact_filename="stimulus_04_hr_minus_resting.png",
    )
    plot_participant_histograms_by_group(
        _DATA_DIR / "hr_resting_group_a.csv",
        _DATA_DIR / "hr_resting_group_b.csv",
    )
    plot_average_stress_score_by_sequence_bar(
        _DATA_DIR / "hr_resting_group_a_scored.csv",
        _DATA_DIR / "hr_resting_group_b_scored.csv",
        title="Mean Stress Score by Stimulus (Group A vs Group B)",
        artifact_filename="stress_score_by_sequence.png",
        sequence_labels=_STRESS_BAR_SEQ_LABELS,
    )
    plot_mean_stress_score_difference_by_sequence_bar(
        _DATA_DIR / "hr_resting_group_a_scored.csv",
        _DATA_DIR / "hr_resting_group_b_scored.csv",
        artifact_filename="stress_score_difference_by_sequence.png",
        sequence_labels=_STRESS_BAR_SEQ_LABELS,
    )
    plot_stress_score_std_between_groups(
        _DATA_DIR / "hr_resting_group_a_scored.csv",
        _DATA_DIR / "hr_resting_group_b_scored.csv",
        artifact_filename="stress_score_std_between_groups.png",
        sequence_labels=_STRESS_BAR_SEQ_LABELS,
    )


if __name__ == "__main__":
    main()
