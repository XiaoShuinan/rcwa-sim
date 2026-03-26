from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal, TypeAlias

import numpy as np

from .materials import sample_material
from .models import MaterialSpec


PermittivityLike: TypeAlias = complex | float | MaterialSpec
BlazeOrientation: TypeAlias = Literal["left", "right"]
SlicingMethod: TypeAlias = Literal["uniform", "chebyshev"]


def resolve_permittivity(material: PermittivityLike, lambda_val: float) -> complex:
    if isinstance(material, MaterialSpec):
        n_value, k_value = sample_material(material, np.asarray([lambda_val], dtype=float))
        return complex(float(n_value[0]), -float(k_value[0])) ** 2
    return complex(material) ** 2


def toeplitz_from_fourier_coeffs(coeffs: np.ndarray, harmonics: int) -> np.ndarray:
    coeffs = np.asarray(coeffs, dtype=np.complex128)
    center_index = len(coeffs) // 2
    size = 2 * harmonics + 1
    basis_orders = np.arange(-harmonics, harmonics + 1, dtype=int)
    matrix = np.empty((size, size), dtype=np.complex128)
    for row, order_row in enumerate(basis_orders):
        for col, order_col in enumerate(basis_orders):
            matrix[row, col] = coeffs[center_index + order_row - order_col]
    return matrix


class BaseOpticalLayer(ABC):
    period: float

    @abstractmethod
    def get_thickness(self) -> float:
        raise NotImplementedError

    @abstractmethod
    def get_eps_toeplitz(self, harmonics: int, lambda_val: float) -> np.ndarray:
        raise NotImplementedError

    @abstractmethod
    def get_inv_eps_toeplitz(self, harmonics: int, lambda_val: float) -> np.ndarray:
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class HomogeneousLayer(BaseOpticalLayer):
    period: float
    thickness: float
    material: PermittivityLike

    def get_thickness(self) -> float:
        return float(self.thickness)

    def get_eps_toeplitz(self, harmonics: int, lambda_val: float) -> np.ndarray:
        size = 2 * harmonics + 1
        epsilon_value = resolve_permittivity(self.material, lambda_val)
        return epsilon_value * np.eye(size, dtype=np.complex128)

    def get_inv_eps_toeplitz(self, harmonics: int, lambda_val: float) -> np.ndarray:
        size = 2 * harmonics + 1
        epsilon_value = resolve_permittivity(self.material, lambda_val)
        return (1.0 / epsilon_value) * np.eye(size, dtype=np.complex128)


@dataclass(frozen=True, slots=True)
class BinaryGratingLayer(BaseOpticalLayer):
    period: float
    thickness: float
    fill_factor: float
    material_a: PermittivityLike
    material_b: PermittivityLike
    x_center_fraction: float = 0.5

    def get_thickness(self) -> float:
        return float(self.thickness)

    def get_eps_toeplitz(self, harmonics: int, lambda_val: float) -> np.ndarray:
        eps_a = resolve_permittivity(self.material_a, lambda_val)
        eps_b = resolve_permittivity(self.material_b, lambda_val)
        coeffs = self._binary_fourier_coefficients(harmonics, eps_a, eps_b)
        return toeplitz_from_fourier_coeffs(coeffs, harmonics)

    def get_inv_eps_toeplitz(self, harmonics: int, lambda_val: float) -> np.ndarray:
        eps_a = resolve_permittivity(self.material_a, lambda_val)
        eps_b = resolve_permittivity(self.material_b, lambda_val)
        coeffs = self._binary_fourier_coefficients(harmonics, 1.0 / eps_a, 1.0 / eps_b)
        return toeplitz_from_fourier_coeffs(coeffs, harmonics)

    def _binary_fourier_coefficients(
        self,
        harmonics: int,
        eps_a: complex,
        eps_b: complex,
    ) -> np.ndarray:
        fill_factor = float(np.clip(self.fill_factor, 0.0, 1.0))
        x_center = float(self.x_center_fraction % 1.0)
        orders = np.arange(-2 * harmonics, 2 * harmonics + 1, dtype=float)
        phase = np.exp(-2j * np.pi * orders * x_center)
        coeffs = (eps_a - eps_b) * fill_factor * np.sinc(orders * fill_factor) * phase
        coeffs[len(coeffs) // 2] += eps_b
        return coeffs.astype(np.complex128)


@dataclass(frozen=True, slots=True)
class SampledMaskLayer(BaseOpticalLayer):
    period: float
    thickness: float
    region_materials: tuple[PermittivityLike, ...]
    region_masks: tuple[np.ndarray, ...]
    _mask_ffts: tuple[np.ndarray, ...] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if len(self.region_materials) != len(self.region_masks):
            raise ValueError("region_materials and region_masks must have the same length.")
        masks = tuple(np.asarray(mask, dtype=float) for mask in self.region_masks)
        if not masks:
            raise ValueError("At least one region mask is required.")
        sample_count = masks[0].size
        if sample_count < 2:
            raise ValueError("SampledMaskLayer requires at least two spatial samples.")
        if any(mask.size != sample_count for mask in masks):
            raise ValueError("All region masks must have the same sample count.")
        mask_sum = np.sum(np.vstack(masks), axis=0)
        if not np.allclose(mask_sum, 1.0, atol=1.0e-3):
            raise ValueError("Region masks must sum to 1 across the unit cell.")

        mask_ffts = tuple(np.fft.fft(mask) / sample_count for mask in masks)
        object.__setattr__(self, "region_masks", masks)
        object.__setattr__(self, "_mask_ffts", mask_ffts)

    def get_thickness(self) -> float:
        return float(self.thickness)

    def get_eps_toeplitz(self, harmonics: int, lambda_val: float) -> np.ndarray:
        coeffs = self._compose_coefficients(harmonics, lambda_val, inverse=False)
        return toeplitz_from_fourier_coeffs(coeffs, harmonics)

    def get_inv_eps_toeplitz(self, harmonics: int, lambda_val: float) -> np.ndarray:
        coeffs = self._compose_coefficients(harmonics, lambda_val, inverse=True)
        return toeplitz_from_fourier_coeffs(coeffs, harmonics)

    def _compose_coefficients(self, harmonics: int, lambda_val: float, inverse: bool) -> np.ndarray:
        orders = np.arange(-2 * harmonics, 2 * harmonics + 1)
        coeffs = np.zeros(orders.size, dtype=np.complex128)
        for material, mask_fft in zip(self.region_materials, self._mask_ffts, strict=True):
            epsilon_value = resolve_permittivity(material, lambda_val)
            if inverse:
                epsilon_value = 1.0 / epsilon_value
            coeffs += epsilon_value * mask_fft[np.mod(orders, mask_fft.size)]
        return coeffs


@dataclass(frozen=True, slots=True)
class StaircaseProfile:
    period: float
    groove_depth: float
    blaze_angle_rad: float
    n_steps: int
    material_a: PermittivityLike
    material_b: PermittivityLike
    orientation: BlazeOrientation = "left"
    slicing_method: SlicingMethod = "chebyshev"

    def build_layers(self) -> list[BinaryGratingLayer]:
        if self.n_steps < 1:
            raise ValueError("n_steps must be at least 1.")
        if self.groove_depth <= 0:
            raise ValueError("groove_depth must be positive.")
        tangent = np.tan(self.blaze_angle_rad)
        if abs(tangent) <= 1.0e-12:
            raise ValueError("blaze_angle_rad is too close to 0 for staircase generation.")

        ramp_width = self.groove_depth / abs(tangent)
        layers: list[BinaryGratingLayer] = []
        for z_center, layer_thickness in slice_centers_and_thicknesses(
            self.groove_depth,
            self.n_steps,
            self.slicing_method,
        ):
            fill_factor = float(np.clip(z_center / ramp_width, 0.0, 1.0))
            if self.orientation == "left":
                x_center = 0.5 * fill_factor
            else:
                x_center = 1.0 - 0.5 * fill_factor
            layers.append(
                BinaryGratingLayer(
                    period=self.period,
                    thickness=layer_thickness,
                    fill_factor=fill_factor,
                    material_a=self.material_a,
                    material_b=self.material_b,
                    x_center_fraction=x_center,
                )
            )
        return layers

    def to_layers(self) -> list[BinaryGratingLayer]:
        return self.build_layers()


@dataclass(frozen=True, slots=True)
class RectangularGratingProfile:
    period: float
    thickness: float
    fill_factor: float
    n_slices: int
    material_a: PermittivityLike
    material_b: PermittivityLike
    x_center_fraction: float = 0.5
    slicing_method: SlicingMethod = "uniform"

    def build_layers(self) -> list[BinaryGratingLayer]:
        if self.n_slices < 1:
            raise ValueError("n_slices must be at least 1.")
        return [
            BinaryGratingLayer(
                period=self.period,
                thickness=slice_thickness,
                fill_factor=self.fill_factor,
                material_a=self.material_a,
                material_b=self.material_b,
                x_center_fraction=self.x_center_fraction,
            )
            for _, slice_thickness in slice_centers_and_thicknesses(
                self.thickness,
                self.n_slices,
                self.slicing_method,
            )
        ]

    def to_layers(self) -> list[BinaryGratingLayer]:
        return self.build_layers()


@dataclass(frozen=True, slots=True)
class ConformalBlazedProfile:
    period: float
    groove_depth: float
    blaze_angle_rad: float
    n_steps: int
    coating_material: PermittivityLike
    substrate_material: PermittivityLike
    superstrate_material: PermittivityLike = 1.0
    normal_coating_thickness: float = 0.0
    geometry_samples: int = 2048
    orientation: BlazeOrientation = "left"
    slicing_method: SlicingMethod = "chebyshev"

    def build_layers(self) -> list[SampledMaskLayer]:
        if self.n_steps < 1:
            raise ValueError("n_steps must be at least 1.")
        vertical_thickness = conformal_vertical_thickness(self.normal_coating_thickness, self.blaze_angle_rad)
        total_height = self.groove_depth + vertical_thickness
        if total_height <= 1.0e-14:
            return []

        sample_count = recommended_geometry_samples(self.geometry_samples, max(3, self.n_steps))
        x_norm = (np.arange(sample_count) + 0.5) / sample_count
        x_phys = self.period * x_norm
        if self.orientation == "right":
            x_phys = self.period - x_phys

        layers: list[SampledMaskLayer] = []
        for z_center, layer_thickness in slice_centers_and_thicknesses(
            total_height,
            self.n_steps,
            self.slicing_method,
        ):
            sub_mask, coat_mask = conformal_layer_masks(
                x_phys=x_phys,
                z_phys=z_center,
                period=self.period,
                groove_depth=self.groove_depth,
                blaze_angle_rad=self.blaze_angle_rad,
                normal_thickness=self.normal_coating_thickness,
            )
            air_mask = ~(sub_mask | coat_mask)
            layers.append(
                SampledMaskLayer(
                    period=self.period,
                    thickness=layer_thickness,
                    region_materials=(
                        self.superstrate_material,
                        self.coating_material,
                        self.substrate_material,
                    ),
                    region_masks=(
                        air_mask.astype(float),
                        coat_mask.astype(float),
                        sub_mask.astype(float),
                    ),
                )
            )
        return layers

    def to_layers(self) -> list[SampledMaskLayer]:
        return self.build_layers()


@dataclass(frozen=True, slots=True)
class GMRStackTemplate:
    period: float
    duty_cycle: float
    grating_thickness: float
    n_slices: int
    ridge_material: PermittivityLike
    groove_material: PermittivityLike
    waveguide_thickness: float = 0.0
    waveguide_material: PermittivityLike | None = None
    cap_thickness: float = 0.0
    cap_material: PermittivityLike | None = None
    slicing_method: SlicingMethod = "uniform"

    def build_layers(self) -> list[BaseOpticalLayer]:
        layers: list[BaseOpticalLayer] = []
        if self.cap_thickness > 0:
            layers.append(
                HomogeneousLayer(
                    period=self.period,
                    thickness=self.cap_thickness,
                    material=self.cap_material if self.cap_material is not None else self.groove_material,
                )
            )
        if self.grating_thickness > 0:
            layers.extend(
                RectangularGratingProfile(
                    period=self.period,
                    thickness=self.grating_thickness,
                    fill_factor=self.duty_cycle,
                    n_slices=self.n_slices,
                    material_a=self.ridge_material,
                    material_b=self.groove_material,
                    slicing_method=self.slicing_method,
                ).to_layers()
            )
        if self.waveguide_thickness > 0:
            layers.append(
                HomogeneousLayer(
                    period=self.period,
                    thickness=self.waveguide_thickness,
                    material=self.waveguide_material if self.waveguide_material is not None else self.ridge_material,
                )
            )
        return layers


@dataclass(frozen=True, slots=True)
class MetalWireGridTemplate:
    period: float
    duty_cycle: float
    wire_thickness: float
    n_slices: int
    metal_material: PermittivityLike
    gap_material: PermittivityLike = 1.0
    slicing_method: SlicingMethod = "uniform"

    def build_layers(self) -> list[BaseOpticalLayer]:
        return RectangularGratingProfile(
            period=self.period,
            thickness=self.wire_thickness,
            fill_factor=self.duty_cycle,
            n_slices=self.n_slices,
            material_a=self.metal_material,
            material_b=self.gap_material,
            slicing_method=self.slicing_method,
        ).to_layers()


@dataclass(frozen=True, slots=True)
class MetasurfaceStripeTemplate:
    period: float
    duty_cycle: float
    feature_thickness: float
    n_slices: int
    feature_material: PermittivityLike
    background_material: PermittivityLike = 1.0
    spacer_thickness: float = 0.0
    spacer_material: PermittivityLike | None = None
    slicing_method: SlicingMethod = "uniform"

    def build_layers(self) -> list[BaseOpticalLayer]:
        layers: list[BaseOpticalLayer] = []
        if self.feature_thickness > 0:
            layers.extend(
                RectangularGratingProfile(
                    period=self.period,
                    thickness=self.feature_thickness,
                    fill_factor=self.duty_cycle,
                    n_slices=self.n_slices,
                    material_a=self.feature_material,
                    material_b=self.background_material,
                    slicing_method=self.slicing_method,
                ).to_layers()
            )
        if self.spacer_thickness > 0:
            layers.append(
                HomogeneousLayer(
                    period=self.period,
                    thickness=self.spacer_thickness,
                    material=self.spacer_material if self.spacer_material is not None else self.background_material,
                )
            )
        return layers


def recommended_geometry_samples(base_samples: int, n_steps: int) -> int:
    target = max(base_samples, 32 * max(3, n_steps))
    return int(2 ** int(np.ceil(np.log2(max(target, 128)))))


def slice_boundaries(total_thickness: float, n_slices: int, slicing_method: SlicingMethod) -> np.ndarray:
    """
    生成沿 z 方向的切片边界。

    - uniform: 传统等厚切片，便于和旧版 staircase 结果对比。
    - chebyshev: 使用 Chebyshev-Gauss-Lobatto 节点
      z_k = 0.5 * h * (1 - cos(pi * k / N))
      在 z=0 与 z=h 两端自动加密。

    这样可以在金属尖角和槽谷附近布置更薄的层厚，显著减轻
    staircase 近似带来的伪共振和 Gibbs 误差。
    """
    if n_slices < 1:
        raise ValueError("n_slices must be at least 1.")
    if total_thickness < 0:
        raise ValueError("total_thickness must be non-negative.")
    if slicing_method == "uniform":
        return np.linspace(0.0, float(total_thickness), n_slices + 1, dtype=float)
    if slicing_method == "chebyshev":
        node_index = np.arange(n_slices + 1, dtype=float)
        return 0.5 * float(total_thickness) * (1.0 - np.cos(np.pi * node_index / n_slices))
    raise ValueError(f"Unsupported slicing method: {slicing_method}")


def slice_centers_and_thicknesses(
    total_thickness: float,
    n_slices: int,
    slicing_method: SlicingMethod,
) -> list[tuple[float, float]]:
    """
    根据切片边界返回每层中心位置和层厚。

    这里显式返回 (z_center, dz)，便于所有 profile 工厂统一复用：
    - z_center 用于估计该层的局部占空比 / 几何状态；
    - dz 用于直接作为 RCWA 层厚参与 S 矩阵传播。
    """
    boundaries = slice_boundaries(total_thickness, n_slices, slicing_method)
    lower = boundaries[:-1]
    upper = boundaries[1:]
    thicknesses = upper - lower
    centers = 0.5 * (lower + upper)
    return [(float(center), float(thickness)) for center, thickness in zip(centers, thicknesses, strict=True)]


def conformal_vertical_thickness(normal_thickness: float, blaze_angle_rad: float) -> float:
    cos_theta = abs(np.cos(blaze_angle_rad))
    if cos_theta < 1.0e-10:
        raise ValueError("blaze_angle_rad is too close to 90 degrees for conformal coating.")
    return float(normal_thickness / cos_theta)


def conformal_layer_masks(
    x_phys: np.ndarray,
    z_phys: float,
    period: float,
    groove_depth: float,
    blaze_angle_rad: float,
    normal_thickness: float,
) -> tuple[np.ndarray, np.ndarray]:
    vertical_thickness = conformal_vertical_thickness(normal_thickness, blaze_angle_rad)
    substrate_mask = z_phys >= (vertical_thickness + groove_depth * (x_phys / period))
    if normal_thickness <= 1.0e-14:
        return substrate_mask, np.zeros_like(substrate_mask, dtype=bool)

    distance_value = distance_to_periodic_sawtooth_boundary(
        x_phys=x_phys,
        z_phys=z_phys,
        period=period,
        groove_depth=groove_depth,
        vertical_thickness=vertical_thickness,
    )
    coating_mask = (~substrate_mask) & (distance_value <= normal_thickness + 1.0e-12)
    return substrate_mask, coating_mask


def distance_to_periodic_sawtooth_boundary(
    x_phys: np.ndarray,
    z_phys: float,
    period: float,
    groove_depth: float,
    vertical_thickness: float,
) -> np.ndarray:
    distance_value = np.full_like(x_phys, np.inf, dtype=float)
    for shift in (-1, 0, 1):
        x_shift = shift * period
        distance_value = np.minimum(
            distance_value,
            point_to_segment_distance(
                x_phys,
                z_phys,
                x_shift,
                vertical_thickness,
                x_shift + period,
                vertical_thickness + groove_depth,
            ),
        )
        distance_value = np.minimum(
            distance_value,
            point_to_segment_distance(
                x_phys,
                z_phys,
                x_shift,
                vertical_thickness,
                x_shift,
                vertical_thickness + groove_depth,
            ),
        )
    return distance_value


def point_to_segment_distance(
    x_value: np.ndarray,
    z_value: float,
    x1: float,
    z1: float,
    x2: float,
    z2: float,
) -> np.ndarray:
    vx = x2 - x1
    vz = z2 - z1
    length2 = vx * vx + vz * vz
    if length2 <= 1.0e-20:
        return np.hypot(x_value - x1, z_value - z1)
    projection = ((x_value - x1) * vx + (z_value - z1) * vz) / length2
    projection = np.clip(projection, 0.0, 1.0)
    closest_x = x1 + projection * vx
    closest_z = z1 + projection * vz
    return np.hypot(x_value - closest_x, z_value - closest_z)
