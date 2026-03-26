from __future__ import annotations

from pathlib import Path

import numpy as np
from openpyxl import load_workbook

from .models import ComparisonMetrics, ReferenceData, SimulationResult


def load_reference_data(file_path: str) -> ReferenceData:
    if not file_path:
        return ReferenceData()

    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"找不到参考文件: {path}")

    rows = load_excel_rows(path)
    if not rows:
        raise ValueError("参考文件为空。")
    if max(len(row) for row in rows) < 6:
        raise ValueError("参考文件至少需要 6 列：TE主级次/波长/TE总效率 和 TM 对应三列。")

    te_main = column_to_float_array(rows, 0)
    te_lambda_nm = column_to_float_array(rows, 1)
    te_total = column_to_float_array(rows, 2)
    tm_main = column_to_float_array(rows, 3)
    tm_lambda_nm = column_to_float_array(rows, 4)
    tm_total = column_to_float_array(rows, 5)

    te_lambda, te_main, te_total = parse_reference_triple(te_lambda_nm, te_main, te_total)
    tm_lambda, tm_main, tm_total = parse_reference_triple(tm_lambda_nm, tm_main, tm_total)

    return ReferenceData(
        file_path=str(path),
        loaded=True,
        te_lambda=te_lambda,
        te_main_curve=te_main,
        te_total_curve=te_total,
        tm_lambda=tm_lambda,
        tm_main_curve=tm_main,
        tm_total_curve=tm_total,
    )


def load_excel_rows(path: Path) -> list[tuple[object, ...]]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = workbook.active
        return [tuple(row) for row in sheet.iter_rows(values_only=True)]
    finally:
        workbook.close()


def column_to_float_array(rows: list[tuple[object, ...]], column_index: int) -> np.ndarray:
    values = [safe_float(row[column_index]) if column_index < len(row) else np.nan for row in rows]
    return np.asarray(values, dtype=float)


def safe_float(value: object) -> float:
    if value is None:
        return np.nan
    if isinstance(value, (int, float, np.integer, np.floating)):
        return float(value)
    raw = str(value).strip()
    if not raw:
        return np.nan
    try:
        return float(raw)
    except ValueError:
        return np.nan


def parse_reference_triple(
    lambda_nm: np.ndarray,
    eta_main: np.ndarray,
    eta_total: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    valid = np.isfinite(lambda_nm) & np.isfinite(eta_main) & np.isfinite(eta_total)
    lambda_um = lambda_nm[valid] * 1.0e-3
    eta_main = eta_main[valid]
    eta_total = eta_total[valid]
    if lambda_um.size == 0:
        return lambda_um, eta_main, eta_total

    if np.nanmax(eta_main) > 1.5:
        eta_main = eta_main / 100.0
    if np.nanmax(eta_total) > 1.5:
        eta_total = eta_total / 100.0

    order = np.argsort(lambda_um)
    return lambda_um[order], eta_main[order], eta_total[order]


def attach_reference_comparison(result: SimulationResult, reference: ReferenceData) -> SimulationResult:
    if not reference.loaded:
        result.reference = reference
        return result

    if "te" in result.by_polarization and reference.te_lambda.size:
        reference.te_main_compare = compare_curve(
            reference.te_lambda,
            reference.te_main_curve,
            result.lambda_values,
            result.by_polarization["te"]["eta_main"],
        )
        reference.te_total_compare = compare_curve(
            reference.te_lambda,
            reference.te_total_curve,
            result.lambda_values,
            result.by_polarization["te"]["total_reflectance"],
        )
    if "tm" in result.by_polarization and reference.tm_lambda.size:
        reference.tm_main_compare = compare_curve(
            reference.tm_lambda,
            reference.tm_main_curve,
            result.lambda_values,
            result.by_polarization["tm"]["eta_main"],
        )
        reference.tm_total_compare = compare_curve(
            reference.tm_lambda,
            reference.tm_total_curve,
            result.lambda_values,
            result.by_polarization["tm"]["total_reflectance"],
        )
    result.reference = reference
    return result


def compare_curve(
    ref_lambda: np.ndarray,
    ref_eta: np.ndarray,
    sim_lambda: np.ndarray,
    sim_eta: np.ndarray,
) -> ComparisonMetrics:
    overlap = (ref_lambda >= float(np.min(sim_lambda))) & (ref_lambda <= float(np.max(sim_lambda)))
    ref_lambda = ref_lambda[overlap]
    ref_eta = ref_eta[overlap]
    if ref_lambda.size == 0:
        raise ValueError("参考曲线与仿真波长范围没有重叠，无法统计残差。")

    sim_interp = np.interp(ref_lambda, sim_lambda, sim_eta)
    diff = sim_interp - ref_eta
    ref_peak_idx = int(np.argmax(ref_eta))
    sim_peak_idx = int(np.argmax(sim_interp))
    mae = float(np.mean(np.abs(diff)))
    bias = float(np.mean(diff))
    std = float(np.std(diff))
    ss_res = float(np.sum(diff**2))
    ss_tot = float(np.sum((ref_eta - np.mean(ref_eta)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0
    return ComparisonMetrics(
        rmse=float(np.sqrt(np.mean(diff**2))),
        mae=mae,
        bias=bias,
        std=std,
        max_abs=float(np.max(np.abs(diff))),
        p95_abs=float(np.percentile(np.abs(diff), 95)),
        r2=float(r2),
        sample_count=int(ref_lambda.size),
        lambda_min=float(ref_lambda[0]),
        lambda_max=float(ref_lambda[-1]),
        ref_peak_lambda=float(ref_lambda[ref_peak_idx]),
        sim_peak_lambda=float(ref_lambda[sim_peak_idx]),
        peak_shift_nm=float(1000.0 * (ref_lambda[sim_peak_idx] - ref_lambda[ref_peak_idx])),
        peak_value_error=float(sim_interp[ref_peak_idx] - ref_eta[ref_peak_idx]),
    )
