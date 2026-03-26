from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
from typing import Callable, Literal

import numpy as np

from .analyzers import BlazedGratingAnalysis, BlazedGratingAnalyzer
from .layers import (
    BaseOpticalLayer,
    ConformalBlazedProfile,
    GMRStackTemplate,
    HomogeneousLayer,
    MetalWireGridTemplate,
    MetasurfaceStripeTemplate,
    conformal_vertical_thickness,
)
from .materials import sample_material, validate_material_range
from .models import (
    ConvergenceEntry,
    Polarization,
    ReferenceData,
    SimulationParams,
    SimulationResult,
    StructureType,
)
from .parallel_sweep import ParallelSweepParams, run_parallel_analysis, run_serial_analysis
from .reference import attach_reference_comparison


ProgressCallback = Callable[[str], None] | None
FieldPolarization = Literal["TE", "TM"]


@dataclass(frozen=True, slots=True)
class StructureBuildResult:
    layers: tuple[BaseOpticalLayer, ...]
    theta_b_deg: float = 0.0
    theta_d_deg: float = 0.0
    groove_depth: float = 0.0
    coating_vertical_thickness: float = 0.0
    structure_height: float = 0.0
    geometry_samples: int = 0


def validate_params(params: SimulationParams) -> None:
    if params.lambda_start <= 0 or params.lambda_stop <= 0:
        raise ValueError("起始波长和终止波长都必须为正数。")
    if params.lambda_stop <= params.lambda_start:
        raise ValueError("终止波长必须大于起始波长。")
    if params.lambda_points < 2:
        raise ValueError("采样点数至少需要为 2。")
    if params.line_density <= 0:
        raise ValueError("每毫米刻线数必须为正数。")
    if params.lambda_c <= 0:
        raise ValueError("中心波长必须为正数。")
    if abs(params.theta_i_deg) >= 89.9:
        raise ValueError("入射角绝对值必须小于 89.9 度。")
    if params.n_superstrate <= 0:
        raise ValueError("入射介质折射率必须为正数。")
    if params.n_layers < 1:
        raise ValueError("层数 n_layers 至少应为 1。")
    if params.n_harmonics < abs(params.blaze_order):
        raise ValueError("谐波数必须覆盖目标衍射级次。")
    if params.geometry_samples < 128:
        raise ValueError("几何采样点数至少应为 128。")
    if params.coating_thickness < 0:
        raise ValueError("保形镀层厚度不能为负数。")
    if params.feature_thickness < 0:
        raise ValueError("特征层厚度不能为负数。")
    if params.waveguide_thickness < 0:
        raise ValueError("波导层厚度不能为负数。")
    if params.spacer_thickness < 0:
        raise ValueError("间隔层厚度不能为负数。")
    if params.cap_thickness < 0:
        raise ValueError("盖层厚度不能为负数。")
    if not 0.0 <= params.duty_cycle <= 1.0:
        raise ValueError("占空比 duty_cycle 必须位于 0 到 1 之间。")
    if params.max_workers < 0:
        raise ValueError("并行进程数不能为负数，0 表示自动。")

    if params.structure_type == "blazed_grating":
        if params.blaze_order == 0:
            raise ValueError("闪耀光栅的目标衍射级次 m 不能为 0。")
        theta_i = np.deg2rad(params.theta_i_deg)
        blaze_geometry(params.lambda_c, params.grating_period, params.blaze_order, theta_i)
    elif params.structure_type == "gmr_filter":
        if params.feature_thickness <= 0 and params.waveguide_thickness <= 0 and params.cap_thickness <= 0:
            raise ValueError("GMR 结构至少需要一个非零厚度的层。")
    elif params.structure_type == "metal_wire_grid":
        if params.feature_thickness <= 0:
            raise ValueError("金属线栅的特征层厚度必须大于 0。")
    elif params.structure_type == "metasurface_1d":
        if params.feature_thickness <= 0 and params.spacer_thickness <= 0:
            raise ValueError("超构表面至少需要非零的特征层或间隔层厚度。")
    else:
        raise ValueError(f"不支持的结构类型：{params.structure_type}")

    validate_material_range(params.coating, params.lambda_range)
    validate_material_range(params.substrate, params.lambda_range)


def run_simulation(
    params: SimulationParams,
    reference: ReferenceData | None = None,
    progress: ProgressCallback = None,
) -> SimulationResult:
    validate_params(params)
    structure = build_structure(params)
    lambda_values = params.lambda_range
    orders = np.arange(-params.n_harmonics, params.n_harmonics + 1, dtype=int)
    target_matches = np.where(orders == params.blaze_order)[0]
    if target_matches.size == 0:
        raise ValueError("目标衍射级次超出了当前谐波截断范围。")
    target_index = int(target_matches[0])

    coating_n, coating_k = sample_material(params.coating, lambda_values)
    substrate_n, substrate_k = sample_material(params.substrate, lambda_values)

    by_polarization: dict[str, dict[str, np.ndarray]] = {}
    pol_list = polarization_set(params.polarization)
    for pol in pol_list:
        if progress:
            mode_text = "并行" if params.use_parallel and lambda_values.size > 1 else "串行"
            progress(f"正在计算 {pol} 偏振，扫描点 {lambda_values.size}，模式：{mode_text}。")
        by_polarization[pol.lower()] = solve_polarized_sweep(
            params=params,
            layers=structure.layers,
            polarization=pol,
        )

    if params.polarization == "Unpolarized":
        eta_main = 0.5 * (by_polarization["te"]["eta_main"] + by_polarization["tm"]["eta_main"])
        efficiency_orders = 0.5 * (
            by_polarization["te"]["eta_orders"] + by_polarization["tm"]["eta_orders"]
        )
        total_reflectance = 0.5 * (
            by_polarization["te"]["total_reflectance"] + by_polarization["tm"]["total_reflectance"]
        )
        bottom_flux = 0.5 * (by_polarization["te"]["bottom_flux"] + by_polarization["tm"]["bottom_flux"])
        absorption_loss = 0.5 * (
            by_polarization["te"]["absorption_loss"] + by_polarization["tm"]["absorption_loss"]
        )
        passivity_excess = 0.5 * (
            by_polarization["te"]["passivity_excess"] + by_polarization["tm"]["passivity_excess"]
        )
    else:
        key = params.polarization.lower()
        eta_main = by_polarization[key]["eta_main"]
        efficiency_orders = by_polarization[key]["eta_orders"]
        total_reflectance = by_polarization[key]["total_reflectance"]
        bottom_flux = by_polarization[key]["bottom_flux"]
        absorption_loss = by_polarization[key]["absorption_loss"]
        passivity_excess = by_polarization[key]["passivity_excess"]

    peak_index = int(np.argmax(eta_main))
    center_index = int(np.argmin(np.abs(lambda_values - params.lambda_c)))
    result = SimulationResult(
        lambda_values=lambda_values,
        orders=orders,
        structure_type=params.structure_type,
        theta_b_deg=structure.theta_b_deg,
        theta_d_deg=structure.theta_d_deg,
        groove_depth=structure.groove_depth,
        coating_normal_thickness=float(params.coating_thickness),
        coating_vertical_thickness=structure.coating_vertical_thickness,
        structure_height=structure.structure_height,
        geometry_samples=structure.geometry_samples,
        target_order=int(params.blaze_order),
        target_index=target_index,
        eta_main=eta_main,
        efficiency_orders=efficiency_orders,
        total_reflectance=total_reflectance,
        bottom_flux=bottom_flux,
        absorption_loss=absorption_loss,
        passivity_excess=passivity_excess,
        peak_efficiency=float(eta_main[peak_index]),
        peak_wavelength=float(lambda_values[peak_index]),
        center_index=center_index,
        coating_n=coating_n,
        coating_k=coating_k,
        substrate_n=substrate_n,
        substrate_k=substrate_k,
        by_polarization=by_polarization,
    )
    if reference is not None and reference.loaded:
        result = attach_reference_comparison(result, deepcopy(reference))
    return result


def run_convergence_study(
    params: SimulationParams,
    layer_values: list[int],
    harmonic_values: list[int],
    reference: ReferenceData | None = None,
    progress: ProgressCallback = None,
) -> list[ConvergenceEntry]:
    validate_params(params)
    entries: list[ConvergenceEntry] = []
    combos = [(layer_count, harmonic_count) for layer_count in layer_values for harmonic_count in harmonic_values]
    for index, (layer_count, harmonic_count) in enumerate(combos, start=1):
        sweep_params = replace(params, n_layers=layer_count, n_harmonics=harmonic_count)
        validate_params(sweep_params)
        if progress:
            progress(
                f"收敛测试 {index}/{len(combos)}："
                f"n_layers={layer_count}, n_harmonics={harmonic_count}"
            )
        result = run_simulation(sweep_params, reference=reference, progress=None)
        entries.append(
            ConvergenceEntry(
                n_layers=layer_count,
                n_harmonics=harmonic_count,
                params=sweep_params,
                result=result,
            )
        )
    return entries


def solve_polarized_sweep(
    params: SimulationParams,
    layers: tuple[BaseOpticalLayer, ...],
    polarization: FieldPolarization,
) -> dict[str, np.ndarray]:
    analyzer = BlazedGratingAnalyzer(target_order=params.blaze_order)
    sweep_params = ParallelSweepParams(
        theta_i=float(np.deg2rad(params.theta_i_deg)),
        layers=layers,
        n_superstrate=float(params.n_superstrate),
        n_substrate=params.substrate,
        harmonics=int(params.n_harmonics),
        polarization=polarization,
        analyzer=analyzer,
    )

    lambda_values = params.lambda_range
    max_workers = None if params.max_workers == 0 else params.max_workers
    if params.use_parallel and lambda_values.size > 1:
        analyses, _ = run_parallel_analysis(sweep_params, lambda_values, max_workers=max_workers)
    else:
        analyses, _ = run_serial_analysis(sweep_params, lambda_values)
    return aggregate_analyses(analyses)


def aggregate_analyses(analyses: list[BlazedGratingAnalysis]) -> dict[str, np.ndarray]:
    if not analyses:
        raise ValueError("没有可用的波长点分析结果。")

    eta_orders = np.column_stack([item.reflected_efficiencies for item in analyses])
    eta_main = np.asarray([item.target_efficiency for item in analyses], dtype=float)
    total_reflectance = np.asarray([item.total_reflectance for item in analyses], dtype=float)
    bottom_flux = np.asarray([item.total_transmittance for item in analyses], dtype=float)
    absorption_loss = np.asarray([item.absorption_loss for item in analyses], dtype=float)
    passivity_excess = np.asarray([item.passivity_excess for item in analyses], dtype=float)
    return {
        "eta_orders": eta_orders,
        "eta_main": eta_main,
        "total_reflectance": total_reflectance,
        "bottom_flux": bottom_flux,
        "absorption_loss": absorption_loss,
        "passivity_excess": passivity_excess,
    }


def build_structure(params: SimulationParams) -> StructureBuildResult:
    builders: dict[StructureType, Callable[[SimulationParams], StructureBuildResult]] = {
        "blazed_grating": build_blazed_structure,
        "gmr_filter": build_gmr_structure,
        "metal_wire_grid": build_metal_wire_grid_structure,
        "metasurface_1d": build_metasurface_structure,
    }
    return builders[params.structure_type](params)


def build_blazed_structure(params: SimulationParams) -> StructureBuildResult:
    theta_i = np.deg2rad(params.theta_i_deg)
    theta_b, theta_d, groove_depth = blaze_geometry(
        params.lambda_c,
        params.grating_period,
        params.blaze_order,
        theta_i,
    )
    orientation = "left" if params.blaze_order < 0 else "right"
    profile = ConformalBlazedProfile(
        period=params.grating_period,
        groove_depth=groove_depth,
        blaze_angle_rad=theta_b,
        n_steps=params.n_layers,
        coating_material=params.coating,
        substrate_material=params.substrate,
        superstrate_material=params.n_superstrate,
        normal_coating_thickness=params.coating_thickness,
        geometry_samples=params.geometry_samples,
        orientation=orientation,
    )
    layers = tuple(profile.to_layers())
    coating_vertical = (
        conformal_vertical_thickness(params.coating_thickness, theta_b)
        if params.coating_thickness > 0
        else 0.0
    )
    structure_height = groove_depth + coating_vertical
    return StructureBuildResult(
        layers=layers,
        theta_b_deg=float(np.rad2deg(theta_b)),
        theta_d_deg=float(np.rad2deg(theta_d)),
        groove_depth=float(groove_depth),
        coating_vertical_thickness=float(coating_vertical),
        structure_height=float(structure_height),
        geometry_samples=int(params.geometry_samples),
    )


def build_gmr_structure(params: SimulationParams) -> StructureBuildResult:
    template = GMRStackTemplate(
        period=params.grating_period,
        duty_cycle=params.duty_cycle,
        grating_thickness=params.feature_thickness,
        n_slices=params.n_layers,
        ridge_material=params.coating,
        groove_material=params.n_superstrate,
        waveguide_thickness=params.waveguide_thickness,
        waveguide_material=params.coating,
        cap_thickness=params.cap_thickness,
        cap_material=params.coating,
    )
    layers = tuple(template.build_layers())
    return StructureBuildResult(
        layers=layers,
        structure_height=float(params.cap_thickness + params.feature_thickness + params.waveguide_thickness),
    )


def build_metal_wire_grid_structure(params: SimulationParams) -> StructureBuildResult:
    template = MetalWireGridTemplate(
        period=params.grating_period,
        duty_cycle=params.duty_cycle,
        wire_thickness=params.feature_thickness,
        n_slices=params.n_layers,
        metal_material=params.coating,
        gap_material=params.n_superstrate,
    )
    layers = list(template.build_layers())
    if params.cap_thickness > 0:
        layers.insert(
            0,
            HomogeneousLayer(
                period=params.grating_period,
                thickness=params.cap_thickness,
                material=params.n_superstrate,
            ),
        )
    return StructureBuildResult(
        layers=tuple(layers),
        structure_height=float(params.cap_thickness + params.feature_thickness),
    )


def build_metasurface_structure(params: SimulationParams) -> StructureBuildResult:
    layers: list[BaseOpticalLayer] = []
    if params.cap_thickness > 0:
        layers.append(
            HomogeneousLayer(
                period=params.grating_period,
                thickness=params.cap_thickness,
                material=params.n_superstrate,
            )
        )
    template = MetasurfaceStripeTemplate(
        period=params.grating_period,
        duty_cycle=params.duty_cycle,
        feature_thickness=params.feature_thickness,
        n_slices=params.n_layers,
        feature_material=params.coating,
        background_material=params.n_superstrate,
        spacer_thickness=params.spacer_thickness,
        spacer_material=params.substrate,
    )
    layers.extend(template.build_layers())
    return StructureBuildResult(
        layers=tuple(layers),
        structure_height=float(params.cap_thickness + params.feature_thickness + params.spacer_thickness),
    )


def blaze_geometry(
    lambda_c: float,
    period: float,
    blaze_order: int,
    theta_i: float,
) -> tuple[float, float, float]:
    sin_theta_d = abs(blaze_order) * lambda_c / period - np.sin(theta_i)
    if abs(sin_theta_d) > 1.0:
        raise ValueError("当前参数下不存在实数的中心衍射角。")
    theta_d = float(np.arcsin(sin_theta_d))
    theta_b = 0.5 * (theta_i + theta_d)
    groove_depth = float(abs(period * np.tan(theta_b)))
    return theta_b, theta_d, groove_depth


def polarization_set(selected: Polarization) -> list[FieldPolarization]:
    if selected == "Unpolarized":
        return ["TE", "TM"]
    return [selected]


def rayleigh_anomalies(params: SimulationParams) -> list[tuple[int, float]]:
    theta_i = np.deg2rad(params.theta_i_deg)
    anomalies: list[tuple[int, float]] = []
    max_order = max(6, abs(params.blaze_order), min(params.n_harmonics, 12))
    for order in range(-max_order, max_order + 1):
        if order == 0:
            continue
        lambda_plus = params.grating_period * params.n_superstrate * (1.0 - np.sin(theta_i)) / order
        lambda_minus = params.grating_period * params.n_superstrate * (-1.0 - np.sin(theta_i)) / order
        for value in (lambda_plus, lambda_minus):
            if value <= 0.0:
                continue
            if params.lambda_start <= value <= params.lambda_stop:
                anomalies.append((order, float(value)))
    anomalies.sort(key=lambda item: item[1])
    unique: list[tuple[int, float]] = []
    for order, value in anomalies:
        if not unique or abs(unique[-1][1] - value) > 1.0e-9 or unique[-1][0] != order:
            unique.append((order, value))
    return unique
