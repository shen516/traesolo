"""模型隐含赔率服务：融合概率 → 公平赔率（去水，1/概率）落库与读取。

公平赔率 = 1 / 概率，不含任何水位；与市场赔率对照用于校准研究。
产品边界：仅供学习/研究/数据分析，不构成投注建议、禁止赌博引导。

数据来源：
- 胜平负：ensemble 最终概率（display probs，含场景主结论）；
- 大小球 / 比分：由最终 λ + Dixon-Coles ρ 重算全量比分矩阵
  （预测存库的 score_matrix 为 5x5 截断版，直接用它会丢尾部概率）。
"""
from __future__ import annotations

import json
import logging

logger = logging.getLogger(__name__)

from db.models import MatchModelOdds
from models.poisson_model import PoissonModel

# 常用大小球盘口线
TOTAL_LINES = (0.5, 1.5, 2.5, 3.5, 4.5)
# 比分赔率取前 N 个
TOP_SCORES = 8


def _fair(prob: float) -> float:
    """公平赔率 = 1/概率；概率过小截断防溢出。"""
    prob = float(prob)
    if prob < 1e-6:
        return None
    return round(1.0 / prob, 2)


def _pack(prob: float) -> dict:
    odds = _fair(prob)
    if odds is None:
        return None
    return {"prob": round(float(prob), 4), "odds": odds}


def compute_model_odds(result: dict) -> dict:
    """从模型预测 result 换算各玩法公平赔率。

    result 需含 home_win_prob/draw_prob/away_win_prob/lambda_home/lambda_away；
    rho 优先取 hyperparams_used.poisson_rho，缺省 0。
    返回 {"wdl": {...}, "totals": {...}, "scores": [...]}，任一输入缺失则对应块为 None。
    """
    out = {"wdl": None, "totals": None, "scores": None}

    home_p = result.get("home_win_prob")
    draw_p = result.get("draw_prob")
    away_p = result.get("away_win_prob")
    if home_p and draw_p and away_p:
        out["wdl"] = {
            "home": _pack(home_p),
            "draw": _pack(draw_p),
            "away": _pack(away_p),
        }

    lh = result.get("lambda_home")
    la = result.get("lambda_away")
    if lh and la:
        hp = result.get("hyperparams_used") or {}
        rho = float(hp.get("poisson_rho") or 0.0)
        matrix = PoissonModel(max_goals=10).predict_score_matrix(
            float(lh), float(la), rho=rho
        )
        # 大小球：全矩阵按总进球聚合（矩阵已归一，尾部完整）
        totals = {}
        for line in TOTAL_LINES:
            over = under = 0.0
            for i in range(matrix.shape[0]):
                for j in range(matrix.shape[1]):
                    if i + j > line:
                        over += matrix[i][j]
                    else:
                        under += matrix[i][j]
            key = str(line)
            totals[f"over_{key}"] = _pack(over)
            totals[f"under_{key}"] = _pack(under)
        out["totals"] = totals

        # 常见比分（合理范围 i+j<=6，与泊松主模型口径一致）
        flat = []
        for i in range(matrix.shape[0]):
            for j in range(matrix.shape[1]):
                if i + j <= 6:
                    flat.append((f"{i}-{j}", matrix[i][j]))
        flat.sort(key=lambda x: x[1], reverse=True)
        scores = []
        for score, prob in flat[:TOP_SCORES]:
            item = _pack(prob)
            if item:
                scores.append({"score": score, **item})
        out["scores"] = scores or None

    return out


def _loads(raw, default=None):
    if not raw:
        return default
    if not isinstance(raw, str):
        return raw
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return default


def to_api_dict(row) -> dict:
    if not row:
        return {}
    return {
        "match_id": row.match_id,
        "model_version": row.model_version,
        "wdl": _loads(row.wdl_json),
        "totals": _loads(row.totals_json),
        "scores": _loads(row.scores_json),
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def get_by_match(db, match_id: str):
    return db.query(MatchModelOdds).filter(
        MatchModelOdds.match_id == match_id
    ).first()


def save_from_result(db, match_id: str, result: dict, model_version: str):
    """计算并落库（每场一行，重算覆盖）。返回落库行；输入不足时返回 None。"""
    odds = compute_model_odds(result)
    if not (odds["wdl"] or odds["totals"]):
        logger.warning("match %s 模型赔率输入不足，跳过落库", match_id)
        return None
    row = get_by_match(db, match_id)
    if row is None:
        row = MatchModelOdds(match_id=match_id)
        db.add(row)
    row.model_version = model_version
    row.wdl_json = json.dumps(odds["wdl"], ensure_ascii=False)
    row.totals_json = json.dumps(odds["totals"], ensure_ascii=False)
    row.scores_json = json.dumps(odds["scores"], ensure_ascii=False)
    db.commit()
    db.refresh(row)
    return row
