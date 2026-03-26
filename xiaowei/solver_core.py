from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Sequence

import numpy as np

from .layers import BaseOpticalLayer


FieldPolarization = Literal["TE", "TM"]


@dataclass(frozen=True, slots=True)
class EigenmodeResult:
    W: np.ndarray
    V: np.ndarray
    q: np.ndarray


@dataclass(frozen=True, slots=True)
class SMatrixResult:
    S11: np.ndarray
    S12: np.ndarray
    S21: np.ndarray
    S22: np.ndarray
    orders: np.ndarray
    kx_normalized: np.ndarray
    incident_index: int
    lambda_val: float
    theta_i_rad: float
    polarization: FieldPolarization
    n_superstrate: complex
    n_substrate: complex
    period: float
    y_superstrate: np.ndarray
    y_substrate: np.ndarray


@dataclass(slots=True)
class RCWAEngine:
    def solve(
        self,
        lambda_val: float,
        theta_i: float,
        layers: Sequence[BaseOpticalLayer],
        n_superstrate: complex,
        n_substrate: complex,
        harmonics: int,
        polarization: FieldPolarization,
    ) -> SMatrixResult:
        return solve_rcwa_stack(
            lambda_val=lambda_val,
            theta_i=theta_i,
            layers=layers,
            n_superstrate=n_superstrate,
            n_substrate=n_substrate,
            harmonics=harmonics,
            polarization=polarization,
        )


def solve_rcwa_stack(
    lambda_val: float,
    theta_i: float,
    layers: Sequence[BaseOpticalLayer],
    n_superstrate: complex,
    n_substrate: complex,
    harmonics: int,
    polarization: FieldPolarization,
) -> SMatrixResult:
    period = infer_period(layers)
    orders = np.arange(-harmonics, harmonics + 1, dtype=int)
    incident_index = harmonics
    eps_super = complex(n_superstrate) ** 2
    eps_sub = complex(n_substrate) ** 2
    k0 = 2.0 * np.pi / lambda_val
    kx_normalized = complex(n_superstrate) * np.sin(theta_i) + orders * (lambda_val / period)
    kx_matrix = np.diag(kx_normalized.astype(np.complex128))

    w_super, v_super, y_super = homogeneous_region(kx_normalized, eps_super, polarization)
    w_sub, v_sub, y_sub = homogeneous_region(kx_normalized, eps_sub, polarization)

    if not layers:
        s_global = interface_scattering(w_super, v_super, w_sub, v_sub)
    else:
        layer_modes: list[EigenmodeResult] = []
        for layer in layers:
            eps_conv = layer.get_eps_toeplitz(harmonics, lambda_val)
            inv_eps_conv = layer.get_inv_eps_toeplitz(harmonics, lambda_val)
            layer_modes.append(layer_eigenmodes(eps_conv, inv_eps_conv, kx_matrix, polarization))

        s_global = interface_scattering(w_super, v_super, layer_modes[0].W, layer_modes[0].V)
        for index, layer in enumerate(layers):
            mode = layer_modes[index]
            s_global = redheffer_star(
                s_global,
                propagation_scattering(mode.q, layer.get_thickness(), k0),
            )
            if index < len(layers) - 1:
                next_mode = layer_modes[index + 1]
                s_global = redheffer_star(
                    s_global,
                    interface_scattering(mode.W, mode.V, next_mode.W, next_mode.V),
                )
        s_global = redheffer_star(
            s_global,
            interface_scattering(layer_modes[-1].W, layer_modes[-1].V, w_sub, v_sub),
        )

    return SMatrixResult(
        S11=s_global["S11"],
        S12=s_global["S12"],
        S21=s_global["S21"],
        S22=s_global["S22"],
        orders=orders,
        kx_normalized=kx_normalized.astype(np.complex128),
        incident_index=incident_index,
        lambda_val=float(lambda_val),
        theta_i_rad=float(theta_i),
        polarization=polarization,
        n_superstrate=complex(n_superstrate),
        n_substrate=complex(n_substrate),
        period=float(period),
        y_superstrate=y_super,
        y_substrate=y_sub,
    )


def infer_period(layers: Sequence[BaseOpticalLayer]) -> float:
    if not layers:
        raise ValueError("At least one periodic layer is required to infer the grating period.")
    periods = [float(layer.period) for layer in layers]
    period = periods[0]
    if not all(np.isclose(period, value) for value in periods[1:]):
        raise ValueError("All layers must share the same period.")
    return period


def layer_eigenmodes(
    eps_conv: np.ndarray,
    inv_eps_conv: np.ndarray,
    kx_matrix: np.ndarray,
    polarization: FieldPolarization,
) -> EigenmodeResult:
    """
    构造单层的本征模矩阵。

    这里严格区分 TE / TM 两种情形：

    1. TE 偏振
       电场平行光栅槽，介电常数卷积矩阵可以直接参与卷积。
       P = I
       Q = E_toeplitz - Kx^2

    2. TM 偏振
       磁场平行光栅槽，epsilon 在金属边界的跳变会导致普通卷积
       形式出现明显 Gibbs 现象，因此必须使用 Li 的逆法则：
       P = I - Kx * E_toeplitz^{-1} * Kx
       Q = E_inv_toeplitz^{-1}

       其中 E_inv_toeplitz 是 1/epsilon 的傅里叶卷积矩阵。
       通过先展开 1/epsilon，再对该卷积矩阵求逆，可以显著改善
       高对比度金属/介质边界的收敛速度和数值稳定性。
    """
    p_matrix, q_matrix = build_layer_pq_matrices(
        eps_conv=eps_conv,
        inv_eps_conv=inv_eps_conv,
        kx_matrix=kx_matrix,
        polarization=polarization,
    )
    omega2 = p_matrix @ q_matrix
    eigvals, w_matrix = np.linalg.eig(omega2)
    q_values = regularize_vector(stable_branch(np.sqrt(eigvals.astype(np.complex128))))
    v_matrix = q_matrix @ w_matrix @ np.diag(1.0 / q_values)
    return EigenmodeResult(W=w_matrix, V=v_matrix, q=q_values)


def build_layer_pq_matrices(
    eps_conv: np.ndarray,
    inv_eps_conv: np.ndarray,
    kx_matrix: np.ndarray,
    polarization: FieldPolarization,
) -> tuple[np.ndarray, np.ndarray]:
    """
    按 Li Fourier Factorization Rules 组装 P / Q 矩阵。

    参数
    ----
    eps_conv:
        epsilon 的 Toeplitz 卷积矩阵。
    inv_eps_conv:
        1/epsilon 的 Toeplitz 卷积矩阵。
    kx_matrix:
        归一化横向波矢对角阵 Kx。
    polarization:
        "TE" 或 "TM"。
    """
    num_orders = eps_conv.shape[0]
    identity = np.eye(num_orders, dtype=np.complex128)
    kx_squared = kx_matrix @ kx_matrix

    if polarization == "TE":
        # TE 情形保持常规卷积即可，数值上最直接。
        p_matrix = identity
        q_matrix = eps_conv - kx_squared
        return p_matrix, q_matrix

    # TM 情形严格执行 Li 逆法则。
    eps_conv_inverse = np.linalg.solve(eps_conv, identity)
    inv_eps_conv_inverse = np.linalg.solve(inv_eps_conv, identity)
    p_matrix = identity - kx_matrix @ eps_conv_inverse @ kx_matrix
    q_matrix = inv_eps_conv_inverse
    return p_matrix, q_matrix


def homogeneous_region(
    kx_normalized: np.ndarray,
    epsilon_region: complex,
    polarization: FieldPolarization,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    num_orders = kx_normalized.size
    w_matrix = np.eye(num_orders, dtype=np.complex128)
    q_values = regularize_vector(
        stable_branch(np.sqrt(np.asarray(epsilon_region - kx_normalized**2, dtype=np.complex128)))
    )
    if polarization == "TE":
        y_values = q_values
    else:
        y_values = epsilon_region / q_values
    return w_matrix, np.diag(y_values), y_values


def stable_branch(values: np.ndarray) -> np.ndarray:
    output = np.asarray(values, dtype=np.complex128).copy()
    tol = 1.0e-12
    for index, value in enumerate(output):
        if np.imag(value) > tol:
            output[index] = -value
        elif abs(np.imag(value)) <= tol and np.real(value) < 0:
            output[index] = -value
    return output


def regularize_vector(values: np.ndarray) -> np.ndarray:
    output = np.asarray(values, dtype=np.complex128).copy()
    output[np.abs(output) < 1.0e-12] = 1.0e-12
    return output


def interface_scattering(
    w_left: np.ndarray,
    v_left: np.ndarray,
    w_right: np.ndarray,
    v_right: np.ndarray,
) -> dict[str, np.ndarray]:
    system_matrix = np.block([[w_left, -w_right], [v_left, v_right]])
    rhs_matrix = np.block([[-w_left, w_right], [v_left, v_right]])
    s_full = np.linalg.solve(system_matrix, rhs_matrix)
    num_orders = w_left.shape[0]
    return {
        "S11": s_full[:num_orders, :num_orders],
        "S12": s_full[:num_orders, num_orders:],
        "S21": s_full[num_orders:, :num_orders],
        "S22": s_full[num_orders:, num_orders:],
    }


def propagation_scattering(q_values: np.ndarray, thickness: float, k0: float) -> dict[str, np.ndarray]:
    x_matrix = np.diag(np.exp(-1j * k0 * q_values * thickness))
    zero_matrix = np.zeros_like(x_matrix)
    return {"S11": zero_matrix, "S12": x_matrix, "S21": x_matrix, "S22": zero_matrix}


def redheffer_star(sa: dict[str, np.ndarray], sb: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    identity = np.eye(sa["S11"].shape[0], dtype=np.complex128)
    left_solve = identity - sb["S11"] @ sa["S22"]
    right_solve = identity - sa["S22"] @ sb["S11"]
    return {
        "S11": sa["S11"] + sa["S12"] @ np.linalg.solve(left_solve, sb["S11"] @ sa["S21"]),
        "S12": sa["S12"] @ np.linalg.solve(left_solve, sb["S12"]),
        "S21": sb["S21"] @ np.linalg.solve(right_solve, sa["S21"]),
        "S22": sb["S22"] + sb["S21"] @ np.linalg.solve(right_solve, sa["S22"] @ sb["S12"]),
    }
