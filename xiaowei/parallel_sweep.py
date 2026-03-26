from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np

from .analyzers import BaseAnalyzer
from .layers import BaseOpticalLayer
from .materials import sample_material
from .models import MaterialSpec
from .solver_core import FieldPolarization, RCWAEngine


@dataclass(frozen=True, slots=True)
class ParallelSweepParams:
    theta_i: float
    layers: tuple[BaseOpticalLayer, ...]
    n_superstrate: complex | float | MaterialSpec
    n_substrate: complex | float | MaterialSpec
    harmonics: int
    polarization: FieldPolarization
    analyzer: BaseAnalyzer


def _run_single_wavelength(task: tuple[float, ParallelSweepParams]) -> tuple[Any, Any]:
    lambda_val, params = task
    engine = RCWAEngine()
    s_matrix_result = engine.solve(
        lambda_val=lambda_val,
        theta_i=params.theta_i,
        layers=params.layers,
        n_superstrate=resolve_index(params.n_superstrate, lambda_val),
        n_substrate=resolve_index(params.n_substrate, lambda_val),
        harmonics=params.harmonics,
        polarization=params.polarization,
    )
    analysis = params.analyzer.analyze(s_matrix_result)
    return analysis, params.analyzer.pack_sweep_value(analysis)


def run_parallel_sweep(
    params: ParallelSweepParams,
    lambda_range: Sequence[float],
    max_workers: int | None = None,
) -> np.ndarray:
    return stack_sweep_outputs(run_parallel_analysis(params, lambda_range, max_workers=max_workers)[1])


def run_parallel_analysis(
    params: ParallelSweepParams,
    lambda_range: Sequence[float],
    max_workers: int | None = None,
) -> tuple[list[Any], list[Any]]:
    lambda_values = np.asarray(lambda_range, dtype=float)
    tasks = [(float(lambda_val), params) for lambda_val in lambda_values]
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        outputs = list(executor.map(_run_single_wavelength, tasks))
    analyses = [item[0] for item in outputs]
    packed = [item[1] for item in outputs]
    return analyses, packed


def run_serial_analysis(
    params: ParallelSweepParams,
    lambda_range: Sequence[float],
) -> tuple[list[Any], list[Any]]:
    analyses: list[Any] = []
    packed: list[Any] = []
    for lambda_val in np.asarray(lambda_range, dtype=float):
        analysis, packed_value = _run_single_wavelength((float(lambda_val), params))
        analyses.append(analysis)
        packed.append(packed_value)
    return analyses, packed


def stack_sweep_outputs(outputs: Sequence[Any]) -> np.ndarray:
    if not outputs:
        return np.asarray([], dtype=float)
    first = outputs[0]
    if np.isscalar(first):
        return np.asarray(outputs)
    try:
        return np.stack([np.asarray(item) for item in outputs], axis=0)
    except ValueError:
        return np.asarray(outputs, dtype=object)


def resolve_index(index_like: complex | float | MaterialSpec, lambda_val: float) -> complex:
    if isinstance(index_like, MaterialSpec):
        n_value, k_value = sample_material(index_like, np.asarray([lambda_val], dtype=float))
        return complex(float(n_value[0]), -float(k_value[0]))
    return complex(index_like)
