from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import numpy as np

from .solver_core import SMatrixResult


@dataclass(frozen=True, slots=True)
class BlazedGratingAnalysis:
    wavelength: float
    target_order: int
    target_efficiency: float
    reflected_amplitude: complex
    reflected_efficiencies: np.ndarray
    transmitted_efficiencies: np.ndarray
    total_reflectance: float
    total_transmittance: float
    absorption_loss: float
    passivity_excess: float


@dataclass(frozen=True, slots=True)
class MetasurfacePhaseResult:
    wavelength: float
    target_order: int
    complex_amplitude: complex
    phase_rad: float


class BaseAnalyzer(ABC):
    @abstractmethod
    def analyze(self, s_matrix_result: SMatrixResult) -> Any:
        raise NotImplementedError

    @abstractmethod
    def pack_sweep_value(self, analysis_result: Any) -> Any:
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class BlazedGratingAnalyzer(BaseAnalyzer):
    target_order: int = -1

    def analyze(self, s_matrix_result: SMatrixResult) -> BlazedGratingAnalysis:
        incident = np.zeros(s_matrix_result.orders.size, dtype=np.complex128)
        incident[s_matrix_result.incident_index] = 1.0

        reflected = s_matrix_result.S11 @ incident
        transmitted = s_matrix_result.S21 @ incident
        incident_admittance = float(np.real(s_matrix_result.y_superstrate[s_matrix_result.incident_index]))
        if incident_admittance <= 0:
            raise ValueError("Incident admittance is non-positive; efficiency extraction is unstable.")

        reflected_efficiencies = np.zeros(s_matrix_result.orders.size, dtype=float)
        transmitted_efficiencies = np.zeros_like(reflected_efficiencies)
        for index in range(s_matrix_result.orders.size):
            scale_r = float(np.real(s_matrix_result.y_superstrate[index]) / incident_admittance)
            if scale_r > 0:
                reflected_efficiencies[index] = scale_r * abs(reflected[index]) ** 2
            scale_t = float(np.real(s_matrix_result.y_substrate[index]) / incident_admittance)
            if scale_t > 0:
                transmitted_efficiencies[index] = scale_t * abs(transmitted[index]) ** 2

        total_reflectance = float(np.sum(reflected_efficiencies))
        total_transmittance = float(np.sum(transmitted_efficiencies))
        power_balance = total_reflectance + total_transmittance
        target_matches = np.where(s_matrix_result.orders == self.target_order)[0]
        if target_matches.size == 0:
            raise ValueError(f"Target order {self.target_order} is outside the harmonic truncation range.")
        target_index = int(target_matches[0])

        return BlazedGratingAnalysis(
            wavelength=s_matrix_result.lambda_val,
            target_order=self.target_order,
            target_efficiency=float(reflected_efficiencies[target_index]),
            reflected_amplitude=complex(reflected[target_index]),
            reflected_efficiencies=reflected_efficiencies,
            transmitted_efficiencies=transmitted_efficiencies,
            total_reflectance=total_reflectance,
            total_transmittance=total_transmittance,
            absorption_loss=max(0.0, 1.0 - power_balance),
            passivity_excess=max(0.0, power_balance - 1.0),
        )

    def pack_sweep_value(self, analysis_result: BlazedGratingAnalysis) -> float:
        return float(analysis_result.target_efficiency)


@dataclass(frozen=True, slots=True)
class MetasurfacePhaseAnalyzer(BaseAnalyzer):
    target_order: int = 0

    def analyze(self, s_matrix_result: SMatrixResult) -> MetasurfacePhaseResult:
        incident = np.zeros(s_matrix_result.orders.size, dtype=np.complex128)
        incident[s_matrix_result.incident_index] = 1.0
        transmitted = s_matrix_result.S21 @ incident
        target_matches = np.where(s_matrix_result.orders == self.target_order)[0]
        if target_matches.size == 0:
            raise ValueError(f"Target order {self.target_order} is outside the harmonic truncation range.")
        target_index = int(target_matches[0])
        complex_amplitude = complex(transmitted[target_index])
        return MetasurfacePhaseResult(
            wavelength=s_matrix_result.lambda_val,
            target_order=self.target_order,
            complex_amplitude=complex_amplitude,
            phase_rad=float(np.angle(complex_amplitude)),
        )

    def pack_sweep_value(self, analysis_result: MetasurfacePhaseResult) -> float:
        return float(analysis_result.phase_rad)
