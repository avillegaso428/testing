#!/usr/bin/env python3
"""AVR step-response assessment graph and metrics from MAT files."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import AutoMinorLocator
from openpyxl import Workbook
from scipy.io import loadmat


def select_mat_file_with_gui(initial_dir: Path) -> Optional[Path]:
    """Open a Tkinter file picker for MAT files and return selected path."""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception:
        return None

    root = tk.Tk()
    root.withdraw()
    root.update()
    selected = filedialog.askopenfilename(
        title="Select MATLAB .mat file",
        initialdir=str(initial_dir),
        filetypes=[("MATLAB files", "*.mat"), ("All files", "*.*")],
    )
    root.destroy()

    if not selected:
        return None
    return Path(selected)


@dataclass
class StepMetrics:
    y0: float
    yss: float
    intended_step_pct: float
    intended_final: float
    delta_intended: float
    t10: Optional[float]
    t90: Optional[float]
    rise_10_90: Optional[float]
    overshoot_pct: float
    overshoot_ratio: float
    damping_ratio: Optional[float]
    peak_time: float
    peak_value: float
    settling_time: Optional[float]
    settling_low: float
    settling_high: float


def _sanitize_filename_part(text: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in text.strip())
    cleaned = "_".join(part for part in cleaned.split("_") if part)
    return cleaned or "signal"


def build_unique_output_paths(base_dir: Path, signal_label: str) -> tuple[Path, Path]:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_label = _sanitize_filename_part(signal_label)
    svg_path = base_dir / f"avr_assessment_{safe_label}_{stamp}.svg"
    xlsx_path = base_dir / f"avr_data_{safe_label}_{stamp}.xlsx"
    return svg_path, xlsx_path


def save_data_to_excel(t: np.ndarray, y: np.ndarray, time_header: str, signal_header: str, out_path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws.cell(row=1, column=1, value=time_header)
    ws.cell(row=1, column=2, value=signal_header)

    for i, (ti, yi) in enumerate(zip(t, y), start=2):
        ws.cell(row=i, column=1, value=float(ti))
        ws.cell(row=i, column=2, value=float(yi))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)


def apply_plot_style() -> None:
    """Apply global plotting style to match report format."""
    plt.rcParams["font.family"] = "serif"
    plt.rcParams["font.serif"] = ["Times New Roman", "DejaVu Serif"]
    plt.rcParams["font.size"] = 12
    plt.rcParams["axes.labelsize"] = 12
    plt.rcParams["axes.titlesize"] = 13
    plt.rcParams["legend.fontsize"] = 12
    plt.rcParams["xtick.labelsize"] = 12
    plt.rcParams["ytick.labelsize"] = 12


def _find_first_crossing(t: np.ndarray, y: np.ndarray, level: float, direction: int) -> Optional[float]:
    idx = np.where(y >= level)[0] if direction >= 0 else np.where(y <= level)[0]
    if len(idx) == 0:
        return None
    return float(t[idx[0]])


def _compute_settling_time(t: np.ndarray, y: np.ndarray, low: float, high: float) -> Optional[float]:
    within = (y >= low) & (y <= high)
    suffix_all_true = np.flip(np.cumprod(np.flip(within.astype(int)))).astype(bool)
    candidates = np.where(suffix_all_true)[0]
    if len(candidates) == 0:
        return None
    return float(t[candidates[0]])


def compute_metrics(
    t: np.ndarray,
    y: np.ndarray,
    settle_band_pct: float = 2.0,
    intended_step_multiple_pct: float = 5.0,
) -> StepMetrics:
    if t.ndim != 1 or y.ndim != 1:
        raise ValueError("t and y must be 1D arrays")
    if len(t) != len(y):
        raise ValueError("t and y length mismatch")
    if len(t) < 3:
        raise ValueError("Need at least 3 samples")

    y0 = float(y[0])
    yss = float(y[-1])
    delta_actual = yss - y0

    if np.isclose(y0, 0.0):
        raise ValueError("Initial value y0 is zero; percentage step rounding is undefined")

    raw_step_pct = 100.0 * (delta_actual / y0)
    intended_step_pct = (
        np.sign(raw_step_pct)
        * intended_step_multiple_pct
        * round(abs(raw_step_pct) / intended_step_multiple_pct)
    )
    if np.isclose(intended_step_pct, 0.0):
        intended_step_pct = raw_step_pct

    intended_final = y0 * (1.0 + intended_step_pct / 100.0)
    delta_intended = intended_final - y0
    direction = 1 if delta_intended >= 0 else -1

    y10 = y0 + 0.1 * delta_intended
    y90 = y0 + 0.9 * delta_intended
    t10 = _find_first_crossing(t, y, y10, direction)
    t90 = _find_first_crossing(t, y, y90, direction)
    rise_10_90 = None if (t10 is None or t90 is None) else t90 - t10

    peak_index = int(np.argmax(y) if direction >= 0 else np.argmin(y))
    peak_value = float(y[peak_index])
    peak_time = float(t[peak_index])

    overshoot_amt = max(0.0, peak_value - intended_final) if direction >= 0 else max(0.0, intended_final - peak_value)
    denom = abs(delta_intended)
    overshoot_ratio = float(overshoot_amt / denom) if denom > 0 else 0.0
    overshoot_pct = 100.0 * overshoot_ratio

    damping_ratio = None
    if overshoot_ratio > 0:
        ln_sp = np.log(overshoot_ratio)
        damping_ratio = float(-ln_sp / np.sqrt(np.pi**2 + ln_sp**2))

    band = abs(settle_band_pct / 100.0 * delta_intended)
    settling_low = intended_final - band
    settling_high = intended_final + band
    settling_time = _compute_settling_time(t, y, settling_low, settling_high)

    return StepMetrics(
        y0=y0,
        yss=yss,
        intended_step_pct=float(intended_step_pct),
        intended_final=float(intended_final),
        delta_intended=float(delta_intended),
        t10=t10,
        t90=t90,
        rise_10_90=rise_10_90,
        overshoot_pct=float(overshoot_pct),
        overshoot_ratio=float(overshoot_ratio),
        damping_ratio=damping_ratio,
        peak_time=peak_time,
        peak_value=peak_value,
        settling_time=settling_time,
        settling_low=float(settling_low),
        settling_high=float(settling_high),
    )


def _to_1d_float_array(arr: np.ndarray) -> np.ndarray:
    arr = np.asarray(arr).squeeze()
    if arr.ndim != 1:
        raise ValueError("Array is not 1D after squeeze")
    return arr.astype(float)


def squeeze_cell(arr: Any) -> np.ndarray:
    """Unwrap MATLAB cell nesting into the innermost array/object."""
    out = arr
    while isinstance(out, np.ndarray) and out.dtype == object and out.size == 1:
        out = out.flat[0]
    return np.asarray(out)


def char_matrix_to_labels(ylabels: np.ndarray) -> list[str]:
    """Convert MATLAB char matrix / cellstr-like array to Python labels."""
    arr = np.asarray(ylabels)

    if arr.dtype.kind in ("U", "S") and arr.ndim == 2:
        return ["".join(row).strip() for row in arr]

    labels: list[str] = []
    flat = arr.ravel() if arr.ndim > 0 else np.asarray([arr])
    for item in flat:
        item_arr = np.asarray(item)
        if item_arr.dtype.kind in ("U", "S"):
            labels.append("".join(item_arr.ravel().tolist()).strip())
        else:
            labels.append(str(item).strip())
    return labels


def _iter_objects(root: Any):
    stack = [root]
    seen = set()
    while stack:
        obj = stack.pop()
        oid = id(obj)
        if oid in seen:
            continue
        seen.add(oid)
        yield obj

        if isinstance(obj, dict):
            stack.extend(obj.values())
        elif isinstance(obj, np.ndarray) and obj.dtype == object:
            stack.extend(list(obj.ravel()))
        else:
            field_names = getattr(obj, "_fieldnames", None)
            if field_names:
                for f in field_names:
                    stack.append(getattr(obj, f, None))


def _find_field_name(candidates: set[str], target: str) -> Optional[str]:
    target_low = target.lower()
    for c in candidates:
        if c.lower() == target_low:
            return c
    return None


def _extract_xy_container(data: dict) -> Optional[tuple[Any, Any, Any]]:
    """Find X, Y, Ylabels anywhere (top-level or nested struct), case-insensitive."""
    for obj in _iter_objects(data):
        if isinstance(obj, dict):
            keys = set(obj.keys())
            kx = _find_field_name(keys, "X")
            ky = _find_field_name(keys, "Y")
            kl = _find_field_name(keys, "Ylabels")
            if kx and ky and kl:
                return obj[kx], obj[ky], obj[kl]
        else:
            field_names = set(getattr(obj, "_fieldnames", []) or [])
            kx = _find_field_name(field_names, "X")
            ky = _find_field_name(field_names, "Y")
            kl = _find_field_name(field_names, "Ylabels")
            if kx and ky and kl:
                return getattr(obj, kx), getattr(obj, ky), getattr(obj, kl)
    return None


def load_one_channel(mat_path: Path, channel_name: Optional[str] = None, time_col: int = 0):
    """Compatibility loader similar to user's working implementation."""
    S = loadmat(mat_path, squeeze_me=False, struct_as_record=False)

    extracted = _extract_xy_container(S)
    if extracted is None:
        keys = sorted([k for k in S.keys() if not k.startswith("__")])
        raise KeyError(
            f'{mat_path} missing "X"/"Y"/"Ylabels" (case-insensitive, top-level or nested). Keys: {keys}'
        )

    X_raw, Y_raw, L_raw = extracted

    X = squeeze_cell(X_raw)
    Y = squeeze_cell(Y_raw)
    Ylabels = squeeze_cell(L_raw)

    X = squeeze_cell(X)
    Y = squeeze_cell(Y)

    X = np.asarray(X)
    Y = np.asarray(Y, dtype=float)

    if X.ndim == 1:
        t = np.asarray(X, dtype=float).ravel()
    else:
        if time_col < 0 or time_col >= X.shape[1]:
            raise ValueError(f"Invalid --time-col={time_col} for X shape={X.shape}")
        t = np.asarray(X[:, time_col], dtype=float).ravel()

    labels = char_matrix_to_labels(Ylabels)

    if Y.ndim == 1:
        Y = Y.reshape(-1, 1)

    idx = 0
    used = labels[0] if labels else "CH1"
    if channel_name and labels:
        target = channel_name.strip().lower()
        for i, lab in enumerate(labels):
            if lab.strip().lower() == target:
                idx = i
                used = labels[i]
                break

    if idx >= Y.shape[1]:
        raise ValueError(f"Selected channel index {idx} out of bounds for Y with {Y.shape[1]} column(s)")

    y = Y[:, idx].astype(float)
    m = np.isfinite(t) & np.isfinite(y)
    return t[m], y[m], used, labels


def load_time_signal_from_mat(
    mat_path: Path,
    time_key: Optional[str],
    signal_key: Optional[str],
    channel_name: Optional[str] = None,
    time_col: int = 0,
) -> tuple[np.ndarray, np.ndarray, str, str]:
    """Load time and signal from MAT.

    Backward compatible with older 3-argument call signatures.
    """
    # First, try X/Y/Ylabels robust path (top-level or nested), mirroring working loader.
    try:
        t, y, used_label, _labels = load_one_channel(mat_path, channel_name=channel_name, time_col=time_col)
        return t, y, "X", used_label
    except Exception:
        pass

    data = loadmat(mat_path, squeeze_me=False, struct_as_record=False)

    valid = {
        k: v
        for k, v in data.items()
        if not k.startswith("__") and np.issubdtype(np.asarray(v).dtype, np.number)
    }

    if time_key and signal_key:
        if time_key not in valid or signal_key not in valid:
            missing = [k for k in (time_key, signal_key) if k not in valid]
            raise KeyError(f"Missing MAT variable(s): {missing}")
        t = _to_1d_float_array(valid[time_key])
        y = _to_1d_float_array(valid[signal_key])
        return t, y, time_key, signal_key

    candidates = []
    for k, v in valid.items():
        arr = np.asarray(v).squeeze()
        if arr.ndim == 1 and len(arr) > 3:
            candidates.append((k, arr.astype(float)))

    for tk, t_arr in candidates:
        if np.all(np.diff(t_arr) >= 0) and np.isclose(t_arr[0], 0.0, atol=1e-6):
            for yk, y_arr in candidates:
                if yk != tk and len(y_arr) == len(t_arr):
                    return t_arr, y_arr, tk, yk

    keys = sorted([k for k in data.keys() if not k.startswith("__")])
    raise ValueError(
        "Could not auto-detect time/signal vectors. "
        "Use --time-key/--signal-key or MAT with X/Y/Ylabels (top-level or nested). "
        f"Available keys: {keys}"
    )


def plot_assessment(
    t: np.ndarray,
    y: np.ndarray,
    metrics: StepMetrics,
    signal_label: str,
    title: str,
    out_path: Path,
    fig_width: float,
    fig_height: float,
    legend_y: float,
    bottom_margin: float,
):
    apply_plot_style()
    fig, ax = plt.subplots(figsize=(fig_width, fig_height))
    ax.plot(t, y, label=signal_label, color="#1f77b4", linewidth=1.8)

    ax.axhline(metrics.settling_low, color="#1f77b4", linestyle="--", linewidth=1.2, label="±band")
    ax.axhline(metrics.settling_high, color="#1f77b4", linestyle="--", linewidth=1.2)

    if metrics.t10 is not None:
        ax.axvline(metrics.t10, color="#1f77b4", linestyle=":", linewidth=1.3, label="t10/t90")
    if metrics.t90 is not None:
        ax.axvline(metrics.t90, color="#1f77b4", linestyle=":", linewidth=1.3)

    ax.scatter([metrics.peak_time], [metrics.peak_value], color="#ff7f0e", label="Peak", zorder=3)

    rise_str = f"{metrics.rise_10_90:.4f}s" if metrics.rise_10_90 is not None else "N/A"
    ts_str = f"{metrics.settling_time:.4f}s" if metrics.settling_time is not None else "N/A"
    zeta_str = f"{metrics.damping_ratio:.4f}" if metrics.damping_ratio is not None else "N/A"

    summary = (
        f"OS={metrics.overshoot_pct:.2f}% | Tr(10-90)={rise_str} | Ts={ts_str} | "
        f"ξ={zeta_str} | y0={metrics.y0:.4f} | yss={metrics.yss:.4f} | Δint={metrics.delta_intended:+.4f}"
    )

    ax.plot([], [], " ", label=summary)

    ax.set_title(title)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel(f"{signal_label} (pu)")

    ax.xaxis.set_minor_locator(AutoMinorLocator(5))
    ax.yaxis.set_minor_locator(AutoMinorLocator(5))
    ax.tick_params(axis="both", which="major", labelsize=12, length=6, width=1.5)
    ax.tick_params(axis="both", which="minor", length=3, width=1.0)
    ax.grid(True, which="major", alpha=0.5, linewidth=1.0)
    ax.grid(True, which="minor", alpha=0.2, linewidth=0.5)

    handles, labels = ax.get_legend_handles_labels()
    ax.legend(
        handles,
        labels,
        loc="upper center",
        bbox_to_anchor=(0.5, legend_y),
        ncol=3,
        fontsize=10,
        frameon=True,
    )

    plt.subplots_adjust(bottom=bottom_margin)
    plt.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def format_console_report(metrics: StepMetrics) -> str:
    lines = [
        "Computed metrics:",
        f"- Intended step (%): {metrics.intended_step_pct:+.0f}%",
        f"- Overshoot (%): {metrics.overshoot_pct:.4f}",
        f"- Overshoot ratio (sp, 0-1): {metrics.overshoot_ratio:.6f}",
        f"- Damping ratio (ξ): {metrics.damping_ratio if metrics.damping_ratio is not None else 'N/A'}",
        f"- t10 (s): {metrics.t10 if metrics.t10 is not None else 'N/A'}",
        f"- t90 (s): {metrics.t90 if metrics.t90 is not None else 'N/A'}",
        f"- Rise time t90-t10 (s): {metrics.rise_10_90 if metrics.rise_10_90 is not None else 'N/A'}",
        f"- Settling time Ts (s): {metrics.settling_time if metrics.settling_time is not None else 'N/A'}",
        f"- Band: [{metrics.settling_low:.6f}, {metrics.settling_high:.6f}]",
    ]
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Load AVR step-response from MAT and generate assessment graph/metrics."
    )
    p.add_argument("--mat-file", type=Path, help="Path to .mat file")
    p.add_argument("--time-key", type=str, default=None, help="MAT variable name for time")
    p.add_argument("--signal-key", type=str, default=None, help="MAT variable name for signal")
    p.add_argument("--channel-name", type=str, default=None, help="Channel name for X/Y/Ylabels MAT format")
    p.add_argument("--time-col", type=int, default=0, help="Time column index in X for X/Y/Ylabels MAT format")
    p.add_argument("--signal-label", type=str, default="Signal", help="Legend/axis label")
    p.add_argument("--title", type=str, default="AVR Assessment", help="Plot title")
    p.add_argument("--settle-band-pct", type=float, default=2.0, help="Settling band percentage")
    p.add_argument(
        "--intended-step-multiple-pct",
        type=float,
        default=5.0,
        help="Round intended step to this multiple in percent (e.g., 5 for 5%%/10%%/15%%)",
    )
    p.add_argument("--output", type=Path, default=None, help="Output SVG path (if omitted, unique timestamp name is used)")
    p.add_argument("--excel-output", type=Path, default=None, help="Output Excel path (if omitted, unique timestamp name is used)")
    p.add_argument("--fig-width", type=float, default=10.5, help="Figure width in inches")
    p.add_argument("--fig-height", type=float, default=6.0, help="Figure height in inches")
    p.add_argument("--legend-y", type=float, default=-0.20, help="Legend vertical anchor (more negative = lower)")
    p.add_argument("--bottom-margin", type=float, default=0.34, help="Bottom margin for legend/title spacing")
    return p.parse_args()


def main() -> None:
    args = parse_args()

    mat_file = args.mat_file
    if mat_file is None:
        script_dir = Path(__file__).resolve().parent
        mat_file = select_mat_file_with_gui(script_dir)
        if mat_file is None:
            user_in = input(
                f"Enter path to .mat file (GUI unavailable/cancelled, default folder: {script_dir}): "
            ).strip()
            if not user_in:
                raise SystemExit("No .mat file path provided.")
            mat_file = Path(user_in)

    if not mat_file.exists():
        raise SystemExit(f"MAT file not found: {mat_file}")

    t, y, tk, yk = load_time_signal_from_mat(
        mat_file,
        time_key=args.time_key,
        signal_key=args.signal_key,
        channel_name=args.channel_name,
        time_col=args.time_col,
    )

    metrics = compute_metrics(
        t,
        y,
        settle_band_pct=args.settle_band_pct,
        intended_step_multiple_pct=args.intended_step_multiple_pct,
    )

    signal_label = args.signal_label if args.signal_label != "Signal" else yk

    auto_svg, auto_xlsx = build_unique_output_paths(mat_file.parent, signal_label)
    output_svg = args.output if args.output is not None else auto_svg
    output_xlsx = args.excel_output if args.excel_output is not None else auto_xlsx

    plot_assessment(
        t,
        y,
        metrics,
        signal_label,
        args.title,
        output_svg,
        fig_width=args.fig_width,
        fig_height=args.fig_height,
        legend_y=args.legend_y,
        bottom_margin=args.bottom_margin,
    )
    save_data_to_excel(t, y, time_header=f"{tk} (s)", signal_header=signal_label, out_path=output_xlsx)

    print(f"Loaded time='{tk}', signal='{yk}' from {mat_file}")
    print(format_console_report(metrics))
    print(f"Saved plot to: {output_svg}")
    print(f"Saved Excel data to: {output_xlsx}")


if __name__ == "__main__":
    main()
