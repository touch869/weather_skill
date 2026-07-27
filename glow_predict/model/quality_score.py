"""品质分模块 — 高云品质、中云品质、云边界散射。"""

import numpy as np
from scipy.ndimage import gaussian_filter


def cloud_quality_score(
    cloud_cover: float,
    optimal_min: float = 0.30,
    optimal_max: float = 0.70,
) -> float:
    """
    云量品质评分：在 [optimal_min, optimal_max] 区间得分最高，
    两侧线性衰减，0 和 1 时为 0。

    >>> cloud_quality_score(0.0)
    0.0
    >>> cloud_quality_score(0.5)
    1.0
    >>> cloud_quality_score(1.0)
    0.0
    """
    if cloud_cover <= 0 or cloud_cover >= 1:
        return 0.0
    if optimal_min <= cloud_cover <= optimal_max:
        return 1.0
    if cloud_cover < optimal_min:
        return cloud_cover / optimal_min
    # cloud_cover > optimal_max
    return (1.0 - cloud_cover) / (1.0 - optimal_max)


def boundary_score(
    grid_values: list[float] | np.ndarray,
    sigma: float = 1.0,
    grid_size: int = 3,
) -> float:
    """
    云边界散射评分：基于 3×3（或 NxN）格点的云量梯度。
    梯度越大 = 云边缘越破碎 = 阳光越能穿透衍射 → 分数越高。

    Args:
        grid_values: NxN 格点展开为一维列表（左上到右下）
        sigma: 高斯平滑参数
        grid_size: 网格边长

    Returns:
        0-1 的分数

    >>> # 均匀云量 → 梯度 0 → 低分
    >>> round(boundary_score([0.5]*9), 1)
    0.0
    >>> # 中心高周围低 → 高梯度 → 高分
    >>> round(boundary_score([0.1, 0.1, 0.1, 0.1, 0.9, 0.1, 0.1, 0.1, 0.1]), 1)
    1.0
    """
    arr = np.array(grid_values, dtype=float).reshape(grid_size, grid_size)
    # 高斯平滑
    smoothed = gaussian_filter(arr, sigma=sigma)
    # 计算梯度（中心差分）
    grad = np.gradient(smoothed)
    grad_magnitude = np.sqrt(grad[0] ** 2 + grad[1] ** 2)
    max_possible = 0.5  # 最大合理梯度
    score = float(np.mean(grad_magnitude) / max_possible)
    return max(0.0, min(1.0, score))


def compute_quality(
    hcc: float,
    mcc: float,
    hcc_grid: list[float],
    mcc_grid: list[float],
    config: dict,
) -> dict:
    """
    计算品质分（高云 + 中云 + 云边界加权合成）。

    Args:
        hcc, mcc: 中心点高云/中云覆盖
        hcc_grid, mcc_grid: NxN 格点云量
        config: scoring.quality 配置字典

    Returns:
        {"score": float, "hcc": float, "mcc": float, "boundary": float}
    """
    q = config
    hcc_s = cloud_quality_score(hcc, q["hcc_optimal_min"], q["hcc_optimal_max"])
    mcc_s = cloud_quality_score(mcc, q["mcc_optimal_min"], q["mcc_optimal_max"])

    # 边界梯度用高云+中云合成
    combined_grid = [(h + m) / 2 for h, m in zip(hcc_grid, mcc_grid)]
    bnd_s = boundary_score(combined_grid, sigma=config.get("gaussian_sigma", 1.0))

    score = (
        hcc_s * q["hcc_weight"]
        + mcc_s * q["mcc_weight"]
        + bnd_s * q["boundary_weight"]
    )

    return {
        "score": max(0.0, min(1.0, score)),
        "hcc": hcc_s,
        "mcc": mcc_s,
        "boundary": bnd_s,
    }
