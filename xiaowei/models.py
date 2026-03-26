from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import numpy as np


Polarization = Literal["TE", "TM", "Unpolarized"]
MaterialMode = Literal["builtin", "csv", "custom"]
StructureType = Literal["blazed_grating", "gmr_filter", "metal_wire_grid", "metasurface_1d"]


@dataclass(slots=True)
class MaterialSpec:
    mode: MaterialMode
    builtin_name: str = ""
    csv_path: str = ""
    n_value: float = 1.0
    k_value: float = 0.0

    @property
    def label(self) -> str:
        if self.mode == "builtin":
            return self.builtin_name
        if self.mode == "csv":
            return Path(self.csv_path).name if self.csv_path else "未选择 CSV"
        return f"自定义 n={self.n_value:.4f}, k={self.k_value:.4f}"


@dataclass(slots=True)
class SimulationParams:
    lambda_start: float
    lambda_stop: float
    lambda_points: int
    theta_i_deg: float
    lambda_c: float
    line_density: float
    blaze_order: int
    n_superstrate: float
    polarization: Polarization
    coating: MaterialSpec
    substrate: MaterialSpec
    coating_thickness: float
    n_layers: int
    n_harmonics: int
    structure_type: StructureType = "blazed_grating"
    duty_cycle: float = 0.5
    feature_thickness: float = 0.2
    waveguide_thickness: float = 0.0
    spacer_thickness: float = 0.0
    cap_thickness: float = 0.0
    geometry_samples: int = 2048
    use_parallel: bool = True
    max_workers: int = 0
    reference_path: str = ""

    @property
    def grating_period(self) -> float:
        return 1000.0 / self.line_density

    @property
    def lambda_range(self) -> np.ndarray:
        return np.linspace(self.lambda_start, self.lambda_stop, self.lambda_points)


@dataclass(slots=True)
class ComparisonMetrics:
    rmse: float
    mae: float
    bias: float
    std: float
    max_abs: float
    p95_abs: float
    r2: float
    sample_count: int
    lambda_min: float
    lambda_max: float
    ref_peak_lambda: float
    sim_peak_lambda: float
    peak_shift_nm: float
    peak_value_error: float


@dataclass(slots=True)
class ReferenceData:
    file_path: str = ""
    loaded: bool = False
    te_lambda: np.ndarray = field(default_factory=lambda: np.array([]))
    te_main_curve: np.ndarray = field(default_factory=lambda: np.array([]))
    te_total_curve: np.ndarray = field(default_factory=lambda: np.array([]))
    tm_lambda: np.ndarray = field(default_factory=lambda: np.array([]))
    tm_main_curve: np.ndarray = field(default_factory=lambda: np.array([]))
    tm_total_curve: np.ndarray = field(default_factory=lambda: np.array([]))
    te_main_compare: ComparisonMetrics | None = None
    te_total_compare: ComparisonMetrics | None = None
    tm_main_compare: ComparisonMetrics | None = None
    tm_total_compare: ComparisonMetrics | None = None


@dataclass(slots=True)
class SimulationResult:
    lambda_values: np.ndarray
    orders: np.ndarray
    structure_type: StructureType
    theta_b_deg: float
    theta_d_deg: float
    groove_depth: float
    coating_normal_thickness: float
    coating_vertical_thickness: float
    structure_height: float
    geometry_samples: int
    target_order: int
    target_index: int
    eta_main: np.ndarray
    efficiency_orders: np.ndarray
    total_reflectance: np.ndarray
    bottom_flux: np.ndarray
    absorption_loss: np.ndarray
    passivity_excess: np.ndarray
    peak_efficiency: float
    peak_wavelength: float
    center_index: int
    coating_n: np.ndarray
    coating_k: np.ndarray
    substrate_n: np.ndarray
    substrate_k: np.ndarray
    by_polarization: dict[str, dict[str, np.ndarray]]
    reference: ReferenceData = field(default_factory=ReferenceData)

    @property
    def max_passivity_excess(self) -> float:
        return float(np.max(self.passivity_excess)) if self.passivity_excess.size else 0.0


@dataclass(slots=True)
class ConvergenceEntry:
    n_layers: int
    n_harmonics: int
    params: SimulationParams
    result: SimulationResult
