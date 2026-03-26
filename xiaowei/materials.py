from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .models import MaterialSpec


BUILTIN_MATERIALS = [
    "铝 Al (Rakic 1998)",
    "金 Au (Rakic 1998)",
    "银 Ag (Rakic 1998)",
    "铬 Cr (Rakic 1998)",
    "氧化镁 MgO (Stephens-Malitson)",
    "BK7 (Sellmeier)",
    "石英 SiO2 (Sellmeier)",
    "空气 Air",
]


@dataclass(slots=True)
class CsvMaterialData:
    lambda_um: np.ndarray
    n_value: np.ndarray
    k_value: np.ndarray


def sample_material(spec: MaterialSpec, lambda_um: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    if spec.mode == "builtin":
        return builtin_optical_constants(spec.builtin_name, lambda_um)
    if spec.mode == "csv":
        csv_data = load_material_csv(Path(spec.csv_path))
        return interpolate_material_csv(csv_data, lambda_um)
    if spec.mode == "custom":
        n_value = np.full_like(lambda_um, spec.n_value, dtype=float)
        k_value = np.full_like(lambda_um, spec.k_value, dtype=float)
        return n_value, k_value
    raise ValueError(f"不支持的材料模式: {spec.mode}")


def validate_material_range(spec: MaterialSpec, lambda_um: np.ndarray) -> None:
    if spec.mode != "csv":
        return
    csv_data = load_material_csv(Path(spec.csv_path))
    lambda_min = float(np.min(csv_data.lambda_um))
    lambda_max = float(np.max(csv_data.lambda_um))
    if lambda_um[0] < lambda_min or lambda_um[-1] > lambda_max:
        raise ValueError(
            f"材料文件 {Path(spec.csv_path).name} 的波长范围不足，只覆盖 "
            f"{lambda_min:.4f} - {lambda_max:.4f} um。"
        )


def load_material_csv(file_path: Path) -> CsvMaterialData:
    if not file_path.exists():
        raise FileNotFoundError(f"找不到材料文件: {file_path}")

    with file_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        rows = [row for row in reader if any(str(cell).strip() for cell in row)]

    if not rows:
        raise ValueError(f"CSV 文件为空: {file_path.name}")

    headers = [normalize_header_token(col) for col in rows[0]]

    lambda_idx = locate_header_index(
        headers,
        ["wavelengthnm", "wavelengthum", "wavelength", "lambdanm", "lambdaum", "wlnm", "wlum", "wl"],
    )
    n_idx = locate_header_index(headers, ["n", "refractiveindexn", "realn", "nreal"])
    k_idx = locate_header_index(headers, ["k", "imagk", "extinctioncoefficient", "extinction", "kimag"])

    if lambda_idx is None or n_idx is None or k_idx is None:
        raise ValueError(f"无法从 CSV 中识别 wavelength / n / k 列: {file_path.name}")

    data_rows = rows[1:]
    lambda_raw = np.array([safe_float(row, lambda_idx) for row in data_rows], dtype=float)
    n_raw = np.array([safe_float(row, n_idx) for row in data_rows], dtype=float)
    k_raw = np.abs(np.array([safe_float(row, k_idx) for row in data_rows], dtype=float))

    scale = 1.0e-3 if "nm" in headers[lambda_idx] else 1.0
    lambda_um = lambda_raw * scale

    valid = np.isfinite(lambda_um) & np.isfinite(n_raw) & np.isfinite(k_raw)
    lambda_um = lambda_um[valid]
    n_raw = n_raw[valid]
    k_raw = k_raw[valid]

    order = np.argsort(lambda_um)
    return CsvMaterialData(lambda_um=lambda_um[order], n_value=n_raw[order], k_value=k_raw[order])


def interpolate_material_csv(csv_data: CsvMaterialData, lambda_um: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    n_interp = np.interp(lambda_um, csv_data.lambda_um, csv_data.n_value)
    k_interp = np.interp(lambda_um, csv_data.lambda_um, csv_data.k_value)
    return n_interp, k_interp


def normalize_header_token(raw_header: str) -> str:
    return "".join(ch.lower() for ch in str(raw_header) if ch.isalnum())


def locate_header_index(headers: list[str], candidates: list[str]) -> int | None:
    candidate_set = set(candidates)
    for idx, token in enumerate(headers):
        if token in candidate_set:
            return idx
    for idx, token in enumerate(headers):
        for candidate in candidates:
            if token.startswith(candidate) or candidate in token:
                return idx
    return None


def safe_float(row: list[str], index: int) -> float:
    if index >= len(row):
        return np.nan
    raw = str(row[index]).strip()
    if not raw:
        return np.nan
    try:
        return float(raw)
    except ValueError:
        return np.nan


def builtin_optical_constants(material_name: str, lambda_um: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    name = material_name.lower()
    if "al " in name:
        return epsilon_to_nk(rakic_lorentz_drude("Al", lambda_um))
    if "au " in name:
        return epsilon_to_nk(rakic_lorentz_drude("Au", lambda_um))
    if "ag " in name:
        return epsilon_to_nk(rakic_lorentz_drude("Ag", lambda_um))
    if "cr " in name:
        return epsilon_to_nk(rakic_lorentz_drude("Cr", lambda_um))
    if "mgo" in name:
        lambda2 = lambda_um**2
        n2 = (
            1
            + 0.48755108 * lambda2 / (lambda2 - 0.04338408**2)
            + 0.39875031 * lambda2 / (lambda2 - 0.09461442**2)
            + 2.3120353 * lambda2 / (lambda2 - 23.793604**2)
        )
        return np.sqrt(np.real(n2)), np.zeros_like(lambda_um)
    if "bk7" in name:
        lambda2 = lambda_um**2
        n2 = (
            1
            + 1.03961212 * lambda2 / (lambda2 - 0.00600069867)
            + 0.231792344 * lambda2 / (lambda2 - 0.0200179144)
            + 1.01046945 * lambda2 / (lambda2 - 103.560653)
        )
        return np.sqrt(np.real(n2)), np.zeros_like(lambda_um)
    if "sio2" in name or "石英" in name:
        lambda2 = lambda_um**2
        n2 = (
            1
            + 0.6961663 * lambda2 / (lambda2 - 0.0684043**2)
            + 0.4079426 * lambda2 / (lambda2 - 0.1162414**2)
            + 0.8974794 * lambda2 / (lambda2 - 9.896161**2)
        )
        return np.sqrt(np.real(n2)), np.zeros_like(lambda_um)
    if "air" in name or "空气" in name:
        return np.ones_like(lambda_um), np.zeros_like(lambda_um)
    raise ValueError(f"未识别的数据库材料: {material_name}")


def rakic_lorentz_drude(material_id: str, lambda_um: np.ndarray) -> np.ndarray:
    params = rakic_parameters(material_id)
    omega_ev = 1.2398419843320026 / lambda_um

    epsilon_value = params["eps_inf"] + np.zeros_like(omega_ev, dtype=np.complex128)
    epsilon_value -= (params["f0"] * params["omega_p"] ** 2) / (
        omega_ev * (omega_ev + 1j * params["gamma0"])
    )

    for fj, gamma_j, omega_j in zip(params["fj"], params["gamma_j"], params["omega_j"], strict=True):
        numerator = fj * params["omega_p"] ** 2
        denominator = omega_j**2 - omega_ev**2 - 1j * gamma_j * omega_ev
        epsilon_value += numerator / denominator
    return epsilon_value


def rakic_parameters(material_id: str) -> dict[str, object]:
    material_id = material_id.upper()
    if material_id == "AL":
        return {
            "eps_inf": 1.065,
            "omega_p": 14.98,
            "f0": 0.523,
            "gamma0": 0.047,
            "fj": [0.227, 0.050, 0.166, 0.030, 4.334],
            "gamma_j": [0.333, 0.312, 1.351, 3.382, 1.313],
            "omega_j": [0.162, 1.544, 1.808, 3.473, 8.216],
        }
    if material_id == "AU":
        return {
            "eps_inf": 1.53,
            "omega_p": 9.03,
            "f0": 0.760,
            "gamma0": 0.053,
            "fj": [0.024, 0.010, 0.071, 0.601, 4.384],
            "gamma_j": [0.241, 0.345, 0.870, 2.494, 2.214],
            "omega_j": [0.415, 0.830, 2.969, 4.304, 13.32],
        }
    if material_id == "AG":
        return {
            "eps_inf": 5.45,
            "omega_p": 9.01,
            "f0": 0.845,
            "gamma0": 0.048,
            "fj": [0.065, 0.124, 0.011, 0.840, 5.646],
            "gamma_j": [3.886, 0.452, 0.065, 0.916, 2.419],
            "omega_j": [0.816, 4.481, 8.185, 9.083, 20.29],
        }
    if material_id == "CR":
        return {
            "eps_inf": 1.0,
            "omega_p": 10.75,
            "f0": 0.168,
            "gamma0": 0.047,
            "fj": [0.151, 0.150, 1.149, 0.825, 0.179],
            "gamma_j": [3.175, 1.305, 2.676, 1.335, 1.0],
            "omega_j": [0.121, 0.543, 1.97, 8.775, 11.18],
        }
    raise ValueError(f"未支持的 Rakic 材料: {material_id}")


def epsilon_to_nk(epsilon_value: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    abs_eps = np.abs(epsilon_value)
    n_value = np.sqrt(np.maximum(0.0, (abs_eps + np.real(epsilon_value)) / 2.0))
    k_value = np.sqrt(np.maximum(0.0, (abs_eps - np.real(epsilon_value)) / 2.0))
    return n_value, k_value
