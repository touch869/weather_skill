"""融合模块 — 品质分 × 惩罚分 × 补充修正 → 最终分数。"""

from model.quality_score import compute_quality
from model.penalty_score import compute_penalty
from model.correction import compute_correction


def fuse(
    quality_result: dict,
    penalty_result: dict,
    correction_result: dict,
) -> dict:
    """
    融合所有因子，合成最终分数。

    公式: final = quality × penalty × (1 + correction_total)

    Args:
        quality_result: compute_quality() 的返回值
        penalty_result: compute_penalty() 的返回值
        correction_result: compute_correction() 的返回值

    Returns:
        完整的预测结果字典
    """
    quality_score = quality_result["score"]
    penalty_score = penalty_result["score"]
    correction_total = correction_result["total"]

    raw = quality_score * penalty_score
    adjusted = raw * (1.0 + correction_total)
    final = max(0.0, min(1.0, adjusted))

    return {
        "final_score": final,
        "quality_score": quality_score,
        "penalty_score": penalty_score,
        "correction_total": correction_total,
        "factors": {
            "score_hcc": quality_result["hcc"],
            "score_mcc": quality_result["mcc"],
            "score_boundary": quality_result["boundary"],
            "score_lcc": penalty_result["lcc"],
            "score_clarity": penalty_result["clarity"],
            "aod_used": penalty_result["aod_used"],
            "pressure_bonus": correction_result["pressure"],
            "wind_penalty": correction_result["wind"],
            "rain_penalty": correction_result["rain"],
        },
    }
