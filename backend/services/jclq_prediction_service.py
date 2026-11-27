"""竞彩篮球预测模型：市场赔率反推 + 历史赛果校准 + 近期状态因子（可选）。

与足球 prediction_runner / ensemble_registry 平行，但建模基础不同：
篮球数据基础只有「赔率 + 赛果」（jclq_match_odds），无球队攻防/ELO 因子，
因此核心方法是市场隐含概率（Shin 去水）+ 历史赛果命中率校准。

M8 阶段1新增可选「近期状态因子」：从既有赛果派生主客近 N 场得分/失分/
胜负率（滚动窗口，仅 process_date < excluded_date 防前视），对主胜概率做
微小调整。由 config.yaml `jclq_factor.enabled` 控制，默认 false 时保持
market_calibrated 基线（纯市场 + 历史校准），不改变输出行为。

输出全玩法概率：胜负（无平）、让分胜负、大小分、胜分差，供分析展示，
**不构成投注建议**（不输出投注金额/期望值）。

建模说明（仅供学习研究）：
- 去水：Shin 迭代法（处理非对称边际最稳，篮球常见）。兜底比例法（proportional）。
- 校准：以历史完赛样本统计该玩法经验命中率，与市场隐含概率按样本量加权
  混合（Brier 最优混合系数 w = n/(n+k)，k 为先验强度）。样本不足时以市场为主。
- 胜分差：市场各档赔率去水得各档概率；某档缺赔率时按剩余档均匀再分配。
- 近期状态因子（可选）：主客近 N 场场均净胜分差 + 胜负率差 → tanh 压缩 →
  对主胜概率的 ±weight 调整，默认关闭。

本模块只读 jclq_match_odds，写 jclq_predictions（幂等 upsert）。
"""
from __future__ import annotations

import json
import logging
import math
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from db import models

logger = logging.getLogger(__name__)

MODEL_VERSION = "lq_v2.0.0"
METHOD = "market_calibrated"

# 先验强度：历史校准样本量达到此值时与市场概率五五开
CALIBRATION_K = 40.0
# 历史赛果校准的最大样本量（防止远期数据主导）
CALIBRATION_MAX_N = 200
# 最小赛果样本量（低于此值不启用校准，纯市场）
CALIBRATION_MIN_N = 5
# 去水迭代上限
SHIN_MAX_ITER = 200
SHIN_TOL = 1e-9

# ===== 近期状态因子（M8 阶段1，可选，默认关闭） =====
# 从既有赛果派生主客近 N 场得失分/胜负率，对主胜概率做 tanh 压缩微调。
# 由 config.yaml `jclq_factor.enabled` 控制；默认 false 时保持 market_calibrated 基线。
FORM_FACTOR_WINDOW = 10        # 近 N 场滚动窗口
FORM_FACTOR_WEIGHT = 0.03      # 因子对主胜概率的最大 ±调整（0.03 = ±3pp）
FORM_FACTOR_MIN_N = 3          # 最小样本量（低于此值不启用因子）
FORM_FACTOR_SCALE = 8.0        # 场均净胜分差 → tanh 压缩尺度（分）


def _load_factor_config() -> Dict[str, Any]:
    """读取 config.yaml 的 jclq_factor 段；缺失/异常时返回默认（禁用）。"""
    try:
        from db.database import config as app_config
        return dict((app_config.get("jclq_factor") or {}) or {})
    except Exception:
        return {}


# 模块级加载因子配置（启动即读一次；enabled 默认 False 回退基线）
_FACTOR_CONFIG = _load_factor_config()
FACTOR_ENABLED = bool(_FACTOR_CONFIG.get("enabled", False))
FORM_FACTOR_WEIGHT = float(_FACTOR_CONFIG.get("weight", FORM_FACTOR_WEIGHT))
FORM_FACTOR_WINDOW = int(_FACTOR_CONFIG.get("window", FORM_FACTOR_WINDOW))
FORM_FACTOR_MIN_N = int(_FACTOR_CONFIG.get("min_n", FORM_FACTOR_MIN_N))
FORM_FACTOR_SCALE = float(_FACTOR_CONFIG.get("scale", FORM_FACTOR_SCALE))

# ===== P2 攻防强度校准（M8 阶段2，可选，默认关闭） =====
# 读取 jclq_team_stats 主客近 N 场得失分（该队视角），计算攻防强度差，
# 对主胜概率做 tanh 压缩微调。由 config.yaml `jclq_factor.defense.enabled` 控制。
_DEFENSE_CONFIG = dict((_FACTOR_CONFIG.get("defense") or {}) or {})
DEFENSE_ENABLED = bool(_DEFENSE_CONFIG.get("enabled", False))
DEFENSE_WEIGHT = float(_DEFENSE_CONFIG.get("weight", 0.02))
DEFENSE_SCALE = float(_DEFENSE_CONFIG.get("scale", 10.0))


# 胜分差档位（与 jclq_trade_crawler.PLAY_OPTION_ORDER.sfc 对齐）
SFC_ORDER = ["11", "12", "13", "14", "15", "16", "01", "02", "03", "04", "05", "06"]
# 胜分差档位 → 区间标签（客胜在前、主胜在后）
SFC_LABELS = {
    "11": "客胜1-5", "12": "客胜6-10", "13": "客胜11-15",
    "14": "客胜16-20", "15": "客胜21-25", "16": "客胜26+",
    "01": "主胜1-5", "02": "主胜6-10", "03": "主胜11-15",
    "04": "主胜16-20", "05": "主胜21-25", "06": "主胜26+",
}


def _load_odds_json(rec: models.JclqMatchOdds) -> Dict[str, Dict[str, Optional[float]]]:
    try:
        return json.loads(rec.odds_json or "{}")
    except (ValueError, TypeError):
        return {}


def _load_subactive_json(rec: models.JclqMatchOdds) -> Dict[str, Any]:
    try:
        return json.loads(rec.subactive_json or "{}")
    except (ValueError, TypeError):
        return {}


def _sanitize_sp(v: Any) -> Optional[float]:
    """把 SP 转 float，剔除无效/非正数。"""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) and f > 1.0 else None


def _pick_odds(odds: Dict[str, Dict[str, Optional[float]]], play: str,
               order: List[str]) -> Dict[str, float]:
    """取某玩法的有效 SP，按 order 顺序返回 {option: sp}。"""
    play_odds = odds.get(play) or {}
    out: Dict[str, float] = {}
    for opt in order:
        sp = _sanitize_sp(play_odds.get(opt))
        if sp is not None:
            out[opt] = sp
    return out


def shin_implied(odds: List[float]) -> Optional[List[float]]:
    """Shin 迭代法去水：输入 1/odds（原始隐含概率），输出无边际概率。

    求解超额边际（overround）的平方根解，迭代至收敛。返回 None 表示
    输入非法（<2 项、含非正数）。
    """
    n = len(odds)
    if n < 2:
        return None
    if any(o <= 0 for o in odds):
        return None
    inv = [1.0 / o for o in odds]
    if any(x <= 0 for x in inv):
        return None
    # 初始 z = (sum(inv) - 1) / n（比例法超额），z ∈ (0,1)
    z = max(0.0, (sum(inv) - 1.0) / n)
    if z <= 0:
        # 无边际（sum<=1）：比例归一
        s = sum(inv)
        return [x / s for x in inv] if s > 0 else None
    for _ in range(SHIN_MAX_ITER):
        # 迭代求解 z，使 sum(sqrt(inv^2 + 4*z*(1-z)*inv)) == 1
        f = sum(math.sqrt(x * x + 4.0 * z * (1.0 - z) * x) for x in inv) - 1.0
        # 数值导数（解析式复杂，用有限差分）
        dz = 1e-6
        z2 = min(1.0 - 1e-9, z + dz)
        f2 = sum(math.sqrt(x * x + 4.0 * z2 * (1.0 - z2) * x) for x in inv) - 1.0
        deriv = (f2 - f) / (z2 - z)
        if abs(deriv) < 1e-12:
            break
        new_z = z - f / deriv
        if not (0.0 < new_z < 1.0):
            new_z = z / 2.0
        if abs(new_z - z) < SHIN_TOL:
            z = new_z
            break
        z = new_z
    denom = [math.sqrt(x * x + 4.0 * z * (1.0 - z) * x) for x in inv]
    s = sum(denom)
    if s <= 0:
        return None
    # 去水概率 p_i = (sqrt(x_i^2 + 4z(1-z)x_i) - 2z(1-z)) / (1 - 2z)
    one_minus_2z = 1.0 - 2.0 * z
    if abs(one_minus_2z) < 1e-12:
        # 退化：z=0.5 时按比例归一
        return [x / s for x in inv]
    probs = [(d - 2.0 * z * (1.0 - z)) / one_minus_2z for d in denom]
    total = sum(probs)
    if total <= 0:
        return None
    # 数值误差修正：归一
    return [p / total for p in probs]


def proportional_implied(odds: List[float]) -> Optional[List[float]]:
    """比例法去水（Shin 兜底）：p_i = (1/odds_i) / sum(1/odds)。"""
    n = len(odds)
    if n < 2:
        return None
    inv = [1.0 / o for o in odds]
    s = sum(inv)
    if s <= 0:
        return None
    return [x / s for x in inv]


def implied_probs(odds: Dict[str, float], order: List[str]) -> Optional[Dict[str, float]]:
    """按 order 顺序对一组 SP 去水，返回 {option: prob}（选项数不足返回 None）。

    优先 Shin，失败退比例法。
    """
    values = [odds[o] for o in order if o in odds and odds[o] > 0]
    if len(values) < 2:
        return None
    probs = shin_implied(values)
    if probs is None:
        probs = proportional_implied(values)
    if probs is None:
        return None
    present = [o for o in order if o in odds and odds[o] > 0]
    if len(present) != len(probs):
        return None
    return dict(zip(present, probs))


# ===== 历史赛果校准 =====

def _outcome_key(play: str, option: str) -> str:
    """把玩法选项映射为赛果判定键。"""
    # sf/rfsf: "1"=主胜 "2"=主负；dxf: "1"=大 "2"=小；sfc: 档位本身
    return option


def _match_outcome(play: str, home: int, away: int, handicap: Optional[float],
                   preset_total: Optional[float]) -> Optional[str]:
    """根据赛果判定某玩法的命中选项；无法判定返回 None。"""
    diff = home - away
    if play in ("sf", "rfsf"):
        if diff == 0:
            # 篮球无平局，但仍防御性处理：让分胜负以含让分判定
            pass
        if play == "sf":
            return "1" if diff > 0 else ("2" if diff < 0 else None)
        # 让分胜负：主队得分+让分 vs 客队
        if handicap is None:
            return None
        adj = home + handicap
        if abs(adj - away) < 1e-9:
            return None  # 打平（让分走盘），无法判定
        return "1" if adj > away else "2"
    if play == "dxf":
        if preset_total is None:
            return None
        total = home + away
        if abs(total - preset_total) < 1e-9:
            return None  # 走盘
        return "1" if total > preset_total else "2"
    if play == "sfc":
        if diff == 0:
            return None
        if diff > 0:
            band = (diff - 1) // 5  # 0..5 → "01".."06"
            return f"{band + 1:02d}"
        band = (-diff - 1) // 5
        return f"{band + 11:02d}"
    return None


def _calibrated_prob(market_p: float, hist_hit: float, n: int) -> float:
    """市场概率与历史命中率加权混合（Brier 最优混合 w = n/(n+k)）。"""
    if n < CALIBRATION_MIN_N:
        return market_p
    w = min(n, CALIBRATION_MAX_N) / (min(n, CALIBRATION_MAX_N) + CALIBRATION_K)
    return (1.0 - w) * market_p + w * hist_hit


# ===== 单场预测 =====

def _calibration_stat(db: Session, play: str, option: str, excluded_date: str) -> Tuple[int, float]:
    """统计历史完赛样本中该选项的命中率（仅统计当前销售日之前的完赛场次）。

    只取 excluded_date 之前（<）的完赛场次，避免前视偏差；并按 process_date
    倒序取最近的 CALIBRATION_MAX_N 条，防止远期数据主导校准。
    """
    rows = (
        db.query(models.JclqMatchOdds.home_goals, models.JclqMatchOdds.away_goals,
                 models.JclqMatchOdds.handicap, models.JclqMatchOdds.preset_total,
                 models.JclqMatchOdds.process_date)
        .filter(
            models.JclqMatchOdds.is_end.is_(True),
            models.JclqMatchOdds.home_goals.isnot(None),
            models.JclqMatchOdds.away_goals.isnot(None),
            models.JclqMatchOdds.process_date < excluded_date,
        )
        .order_by(models.JclqMatchOdds.process_date.desc())
        .limit(CALIBRATION_MAX_N)
        .all()
    )
    hits = 0
    total = 0
    for home, away, hcp, preset, _pdate in rows:
        outcome = _match_outcome(play, int(home), int(away), float(hcp) if hcp is not None else None,
                                 float(preset) if preset is not None else None)
        if outcome is None:
            continue
        total += 1
        if outcome == option:
            hits += 1
    if total == 0:
        return 0, 0.0
    return total, hits / total


def _calibration_cached(db: Session, cache: Optional[Dict[str, Tuple[int, float]]],
                        play: str, option: str, process_date: str) -> Tuple[int, float]:
    """带缓存的校准统计：同一 (play, option, process_date) 只查库一次。

    cache 为 None 时不缓存（单场调用直接查库，行为不变）。
    key 含 process_date，跨销售日批量计算也不会用错校准样本。
    """
    if cache is None:
        return _calibration_stat(db, play, option, process_date)
    key = (play, option, process_date)
    if key not in cache:
        cache[key] = _calibration_stat(db, play, option, process_date)
    return cache[key]


def _sfc_hist_distribution(db: Session, excluded_date: str) -> Tuple[int, Dict[str, float]]:
    """统计历史完赛场次的胜分差档位分布（12 档频率，归一）。

    返回 (总样本数, {档位: 频率})；无有效样本返回 (0, {})。
    与 _calibration_stat 一致：只取 excluded_date 之前（<）的完赛场次，
    避免前视偏差；按 process_date 倒序取最近 CALIBRATION_MAX_N 条。
    """
    rows = (
        db.query(models.JclqMatchOdds.home_goals, models.JclqMatchOdds.away_goals,
                 models.JclqMatchOdds.process_date)
        .filter(
            models.JclqMatchOdds.is_end.is_(True),
            models.JclqMatchOdds.home_goals.isnot(None),
            models.JclqMatchOdds.away_goals.isnot(None),
            models.JclqMatchOdds.process_date < excluded_date,
        )
        .order_by(models.JclqMatchOdds.process_date.desc())
        .limit(CALIBRATION_MAX_N)
        .all()
    )
    counts: Dict[str, int] = {}
    total = 0
    for home, away, _pdate in rows:
        outcome = _match_outcome("sfc", int(home), int(away), None, None)
        if outcome is None:
            continue
        counts[outcome] = counts.get(outcome, 0) + 1
        total += 1
    if total == 0:
        return 0, {}
    return total, {k: v / total for k, v in counts.items()}


def _sfc_distribution_cached(db: Session, cache: Optional[Dict[Any, Any]],
                             process_date: str) -> Tuple[int, Dict[str, float]]:
    """带缓存的胜分差历史分布：同 process_date 只查库一次（避免 N+1）。"""
    if cache is None:
        return _sfc_hist_distribution(db, process_date)
    key = ("sfc_dist", process_date)
    if key not in cache:
        cache[key] = _sfc_hist_distribution(db, process_date)
    return cache[key]


# ===== 近期状态因子（M8 阶段1） =====

def _recent_form_factors(db: Session, home_team_id: str, away_team_id: str,
                         excluded_date: str) -> Optional[Dict[str, float]]:
    """派生主客近 N 场近期状态因子（滚动窗口，防前视）。

    从 jclq_match_odds 既有赛果派生（不依赖新表/爬虫）：
    - home_n / away_n：主客近 N 场完赛样本数
    - home_avg_margin / away_avg_margin：场均净胜分差（得分-失分，主客各自视角）
    - home_win_rate / away_win_rate：近 N 场胜负率
    - margin_diff：主客场均净胜分差差（home - away，正=主队状态更热）
    - win_rate_diff：主客胜负率差（home - away）
    - adj：对主胜概率的 tanh 压缩调整量（∈ [-WEIGHT, +WEIGHT]）

    仅统计 process_date < excluded_date 的完赛场次（防前视）；且当前销售日
    之前已有完赛样本（样本量 >= FORM_FACTOR_MIN_N）才返回因子，否则返回 None
    （调用方回退纯市场 + 历史校准基线）。
    """
    # 主队近 N 场（作为主队视角的完赛样本）
    home_rows = (
        db.query(models.JclqMatchOdds.home_goals, models.JclqMatchOdds.away_goals)
        .filter(
            models.JclqMatchOdds.home_team_id == home_team_id,
            models.JclqMatchOdds.is_end.is_(True),
            models.JclqMatchOdds.home_goals.isnot(None),
            models.JclqMatchOdds.away_goals.isnot(None),
            models.JclqMatchOdds.process_date < excluded_date,
        )
        .order_by(models.JclqMatchOdds.process_date.desc())
        .limit(FORM_FACTOR_WINDOW)
        .all()
    )
    # 客队近 N 场（作为客队视角的完赛样本）
    away_rows = (
        db.query(models.JclqMatchOdds.home_goals, models.JclqMatchOdds.away_goals)
        .filter(
            models.JclqMatchOdds.away_team_id == away_team_id,
            models.JclqMatchOdds.is_end.is_(True),
            models.JclqMatchOdds.home_goals.isnot(None),
            models.JclqMatchOdds.away_goals.isnot(None),
            models.JclqMatchOdds.process_date < excluded_date,
        )
        .order_by(models.JclqMatchOdds.process_date.desc())
        .limit(FORM_FACTOR_WINDOW)
        .all()
    )

    def _aggregate(rows: List[Any], is_home_view: bool) -> Optional[Tuple[int, float, float]]:
        """返回 (样本数, 场均净胜分差, 胜负率)；无有效样本返回 None。

        is_home_view：该队是否为主队视角。主队视角净胜 = home - away；
        客队视角净胜 = away - home（该队为客队时得分在 away_goals）。
        """
        if not rows:
            return None
        margins = []
        wins = 0
        for hg, ag in rows:
            if is_home_view:
                m = int(hg) - int(ag)
            else:
                m = int(ag) - int(hg)
            margins.append(m)
            if m > 0:
                wins += 1
        n = len(margins)
        if n == 0:
            return None
        return n, sum(margins) / n, wins / n

    home = _aggregate(home_rows, is_home_view=True)
    away = _aggregate(away_rows, is_home_view=False)
    if home is None or away is None:
        return None
    home_n, home_margin, home_wr = home
    away_n, away_margin, away_wr = away
    if home_n < FORM_FACTOR_MIN_N or away_n < FORM_FACTOR_MIN_N:
        return None

    margin_diff = home_margin - away_margin
    win_rate_diff = home_wr - away_wr
    # tanh 压缩：净胜分差差为主，胜负率差为辅（各占一半权重）
    raw = 0.5 * math.tanh(margin_diff / FORM_FACTOR_SCALE) + 0.5 * math.tanh(win_rate_diff)
    adj = max(-FORM_FACTOR_WEIGHT, min(FORM_FACTOR_WEIGHT, raw * FORM_FACTOR_WEIGHT))
    return {
        "home_n": home_n,
        "away_n": away_n,
        "home_avg_margin": round(home_margin, 4),
        "away_avg_margin": round(away_margin, 4),
        "home_win_rate": round(home_wr, 4),
        "away_win_rate": round(away_wr, 4),
        "margin_diff": round(margin_diff, 4),
        "win_rate_diff": round(win_rate_diff, 4),
        "adj": round(adj, 6),
    }


def _defense_factor(db: Session, fixture_id: Optional[str]) -> Optional[Dict[str, float]]:
    """读取 jclq_team_stats 主客近 N 场得失分，计算攻防强度差（M8 阶段2）。

    攻防强度 = 该队场均净胜分（points_for - points_against，该队视角）。
    主客攻防强度差 = home_net - away_net；正值表示主队近期攻防净效更强。
    用 tanh 压缩微调主胜概率（幅度受 DEFENSE_WEIGHT 限制）。
    缺任一队统计或字段为空时返回 None（回退基线）。
    """
    fid = str(fixture_id or "").strip()
    if not fid:
        return None
    home = (
        db.query(models.JclqTeamStat)
        .filter_by(match_id_500=fid, is_home=True)
        .first()
    )
    away = (
        db.query(models.JclqTeamStat)
        .filter_by(match_id_500=fid, is_home=False)
        .first()
    )
    if home is None or away is None:
        return None
    if None in (home.points_for, home.points_against, away.points_for, away.points_against):
        return None
    home_net = int(home.points_for) - int(home.points_against)
    away_net = int(away.points_for) - int(away.points_against)
    diff = home_net - away_net
    adj = max(-DEFENSE_WEIGHT, min(DEFENSE_WEIGHT, math.tanh(diff / DEFENSE_SCALE) * DEFENSE_WEIGHT))
    return {
        "home_points_for": int(home.points_for),
        "home_points_against": int(home.points_against),
        "away_points_for": int(away.points_for),
        "away_points_against": int(away.points_against),
        "home_net": home_net,
        "away_net": away_net,
        "defense_diff": round(diff, 4),
        "adj": round(adj, 6),
    }


def predict_match(db: Session, rec: models.JclqMatchOdds,
                  calib_cache: Optional[Dict[Any, Any]] = None) -> Dict[str, Any]:
    """对单个竞篮场次计算预测，并 upsert 到 jclq_predictions。

    返回预测结果字典（含 process_id、各玩法概率、建议方向）。
    calib_cache：可选的校准统计缓存（同 process_date 批量计算复用，避免 N+1）。
    """
    odds = _load_odds_json(rec)
    process_date = rec.process_date or ""

    result: Dict[str, Any] = {
        "process_id": rec.process_id,
        "process_date": process_date,
        "match_num": rec.match_num,
        "league_name": rec.league_name,
        "home_name": rec.home_name,
        "away_name": rec.away_name,
        "match_date": rec.match_date,
        "match_time": rec.match_time,
        "handicap": float(rec.handicap) if rec.handicap is not None else None,
        "preset_total": float(rec.preset_total) if rec.preset_total is not None else None,
        "is_end": bool(rec.is_end),
        "model_version": MODEL_VERSION,
        "method": METHOD,
        "sample_size": 0,
        "calibration_note": "",
        "calibrated": False,
        # 全玩法键默认 None，缺失时保持结构完整（upsert 幂等）
        "home_win_prob": None,
        "away_win_prob": None,
        "pick_sf": None,
        "handicap_home_prob": None,
        "handicap_away_prob": None,
        "pick_rfsf": None,
        "over_prob": None,
        "under_prob": None,
        "pick_dxf": None,
        "pick_sfc": None,
    }

    # 0) 近期状态因子（M8 阶段1，可选；默认关闭时保持基线）
    form_factor: Optional[Dict[str, float]] = None
    factor_note = ""
    if FACTOR_ENABLED and rec.home_team_id and rec.away_team_id:
        form_factor = _recent_form_factors(db, rec.home_team_id, rec.away_team_id, process_date)
    if form_factor:
        result["form_factor"] = form_factor
        factor_note = f"状态因子 adj={form_factor['adj']:+.4f}"

    # 0b) P2 攻防强度校准（M8 阶段2，可选；默认关闭时保持基线）
    defense_factor: Optional[Dict[str, float]] = None
    if DEFENSE_ENABLED:
        defense_factor = _defense_factor(db, getattr(rec, "fixture_id", None))
    if defense_factor:
        result["defense_factor"] = defense_factor
        factor_note = f"{factor_note}; " if factor_note else ""
        factor_note += f"攻防校准 adj={defense_factor['adj']:+.4f}"

    # 1) 胜负（无平）
    sf = _pick_odds(odds, "sf", ["1", "2"])
    sf_probs = implied_probs(sf, ["1", "2"])
    if sf_probs:
        n, hit_h = _calibration_cached(db, calib_cache, "sf", "1", process_date)
        if n >= CALIBRATION_MIN_N:
            p_home = _calibrated_prob(sf_probs["1"], hit_h, n)
            p_away = 1.0 - p_home
            result["calibrated"] = True
            result["sample_size"] = n
            result["calibration_note"] = f"胜负历史校准 n={n}"
        else:
            p_home, p_away = sf_probs["1"], sf_probs["2"]
            result["calibration_note"] = "胜负未校准（历史样本不足）"
        # 近期状态因子 + P2 攻防校准微调（对主胜概率做对称调整，再归一）
        total_adj = 0.0
        if form_factor:
            total_adj += form_factor["adj"]
        if defense_factor:
            total_adj += defense_factor["adj"]
        if total_adj:
            p_home = max(0.001, min(0.999, p_home + total_adj))
            p_away = 1.0 - p_home
        result["home_win_prob"] = round(p_home, 4)
        result["away_win_prob"] = round(p_away, 4)
        result["pick_sf"] = "H" if p_home >= p_away else "A"

    # 2) 让分胜负
    rfsf = _pick_odds(odds, "rfsf", ["1", "2"])
    rfsf_probs = implied_probs(rfsf, ["1", "2"])
    if rfsf_probs:
        n, hit_h = _calibration_cached(db, calib_cache, "rfsf", "1", process_date)
        if n >= CALIBRATION_MIN_N:
            p_home = _calibrated_prob(rfsf_probs["1"], hit_h, n)
            p_away = 1.0 - p_home
        else:
            p_home, p_away = rfsf_probs["1"], rfsf_probs["2"]
        result["handicap_home_prob"] = round(p_home, 4)
        result["handicap_away_prob"] = round(p_away, 4)
        result["pick_rfsf"] = "H" if p_home >= p_away else "A"

    # 3) 大小分
    dxf = _pick_odds(odds, "dxf", ["1", "2"])
    dxf_probs = implied_probs(dxf, ["1", "2"])
    if dxf_probs:
        n, hit_o = _calibration_cached(db, calib_cache, "dxf", "1", process_date)
        if n >= CALIBRATION_MIN_N:
            p_over = _calibrated_prob(dxf_probs["1"], hit_o, n)
            p_under = 1.0 - p_over
        else:
            p_over, p_under = dxf_probs["1"], dxf_probs["2"]
        result["over_prob"] = round(p_over, 4)
        result["under_prob"] = round(p_under, 4)
        result["pick_dxf"] = "O" if p_over >= p_under else "U"

    # 4) 胜分差（各档）
    sfc = _pick_odds(odds, "sfc", SFC_ORDER)
    sfc_probs = implied_probs(sfc, SFC_ORDER)
    if sfc_probs:
        # 历史校准：整体档位分布校准（避免单档样本稀疏 → 噪声/过拟合）。
        # 用历史完赛的档位分布（保留序结构、样本充足）与市场档位概率
        # 按 w = n/(n+K) 加权混合；历史无有效样本或样本过少时不校准。
        sfc_calibrated: Dict[str, float] = {}
        n_hist, hist_dist = _sfc_distribution_cached(db, calib_cache, process_date)
        if n_hist >= CALIBRATION_MIN_N:
            w = min(n_hist, CALIBRATION_MAX_N) / (min(n_hist, CALIBRATION_MAX_N) + CALIBRATION_K)
            for opt in SFC_ORDER:
                if opt not in sfc_probs:
                    continue
                hist_p = hist_dist.get(opt, 0.0)
                sfc_calibrated[opt] = (1.0 - w) * sfc_probs[opt] + w * hist_p
            result["calibrated"] = True
            result["sample_size"] = max(result["sample_size"], n_hist)
            result["calibration_note"] = f"胜分差整体分布校准 n={n_hist}"
        else:
            sfc_calibrated = dict(sfc_probs)
            result["calibration_note"] = "胜分差未校准（历史样本不足）"
        # 归一
        s_total = sum(sfc_calibrated.values())
        if s_total > 0:
            sfc_calibrated = {k: v / s_total for k, v in sfc_calibrated.items()}
        result["score_diff"] = {k: round(v, 4) for k, v in sfc_calibrated.items()}
        # 建议方向：概率最大档
        best = max(sfc_calibrated, key=sfc_calibrated.get)
        result["pick_sfc"] = best

    # 统一追加因子备注（避免被 sfc 块覆盖）
    if factor_note:
        existing_note = result.get("calibration_note") or ""
        result["calibration_note"] = f"{existing_note}; {factor_note}" if existing_note else factor_note

    return result


def upsert_prediction(db: Session, pred: Dict[str, Any]) -> models.JclqPrediction:
    """把单场预测 upsert 到 jclq_predictions。返回 ORM 记录。"""
    process_id = pred["process_id"]
    process_date = pred["process_date"] or ""
    existing = (
        db.query(models.JclqPrediction)
        .filter_by(process_id=process_id, process_date=process_date)
        .first()
    )
    if existing:
        rec = existing
    else:
        rec = models.JclqPrediction(process_id=process_id, process_date=process_date)
        db.add(rec)

    rec.match_num = pred.get("match_num")
    rec.league_name = pred.get("league_name")
    rec.home_name = pred.get("home_name")
    rec.away_name = pred.get("away_name")
    rec.match_date = pred.get("match_date")
    rec.match_time = pred.get("match_time")
    rec.handicap = pred.get("handicap")
    rec.preset_total = pred.get("preset_total")
    rec.is_end = bool(pred.get("is_end"))
    rec.model_version = pred.get("model_version", MODEL_VERSION)
    rec.method = pred.get("method", METHOD)
    rec.home_win_prob = pred.get("home_win_prob")
    rec.away_win_prob = pred.get("away_win_prob")
    rec.handicap_home_prob = pred.get("handicap_home_prob")
    rec.handicap_away_prob = pred.get("handicap_away_prob")
    rec.over_prob = pred.get("over_prob")
    rec.under_prob = pred.get("under_prob")
    rec.score_diff_json = json.dumps(pred.get("score_diff") or {}, ensure_ascii=False,
                                     separators=(",", ":"))
    rec.pick_sf = pred.get("pick_sf")
    rec.pick_rfsf = pred.get("pick_rfsf")
    rec.pick_dxf = pred.get("pick_dxf")
    rec.pick_sfc = pred.get("pick_sfc")
    rec.sample_size = pred.get("sample_size")
    rec.calibration_note = pred.get("calibration_note")
    rec.meta_json = json.dumps({
        "method": pred.get("method", METHOD),
        "model_version": pred.get("model_version", MODEL_VERSION),
        "calibrated": bool(pred.get("calibrated")),
        "source": "jclq_match_odds",
        # 近期状态因子（M8 阶段1，仅后端计算与展示备注，不构成投注建议）
        "form_factor": pred.get("form_factor"),
        # P2 攻防强度校准（M8 阶段2，仅后端计算与展示备注，不构成投注建议）
        "defense_factor": pred.get("defense_factor"),
    }, ensure_ascii=False, separators=(",", ":"))
    rec.updated_at = datetime.now()
    return rec


def calculate_and_store(db: Session, recs: List[models.JclqMatchOdds]) -> Dict[str, int]:
    """批量计算并落库。返回统计。

    同一批内复用校准统计缓存（key 含 process_date，跨销售日安全），
    避免每场每玩法重复查询历史完赛样本（N+1 → 每销售日每种玩法仅 1 次）。
    """
    calib_cache: Dict[Any, Any] = {}
    n = 0
    for rec in recs:
        pred = predict_match(db, rec, calib_cache=calib_cache)
        upsert_prediction(db, pred)
        n += 1
    try:
        db.commit()
    except Exception as e:  # noqa: BLE001
        db.rollback()
        logger.warning("jclq prediction commit failed: %s", e)
        raise
    return {"predicted": n}


def query_predictions(
    db: Session,
    play: str = "sf",
    process_date: Optional[str] = None,
    league_name: Optional[str] = None,
    limit: int = 500,
) -> List[Dict[str, Any]]:
    """查询已落库的预测列表（按玩法过滤）。

    play: sf | rfsf | dxf | sfc | dg | hhgg
    dg/hhgg 仅作展示聚合（按 sf 返回主概率），数据层以具体玩法为准。
    """
    q = db.query(models.JclqPrediction)
    if process_date:
        q = q.filter(models.JclqPrediction.process_date == process_date)
    else:
        latest = (
            db.query(func.max(models.JclqPrediction.process_date)).scalar()
        )
        if latest:
            q = q.filter(models.JclqPrediction.process_date == latest)
    if league_name:
        q = q.filter(models.JclqPrediction.league_name == league_name)
    q = q.order_by(models.JclqPrediction.match_num)
    recs = q.limit(min(int(limit or 500), 500)).all()

    out = []
    for rec in recs:
        item = _pred_to_dict(rec)
        # dg/hhgg 聚合视图：按 sf 主概率 + 让分/大小展示
        if play in ("dg", "hhgg"):
            pass
        out.append(item)
    return out


def _pred_to_dict(rec: models.JclqPrediction) -> Dict[str, Any]:
    try:
        score_diff = json.loads(rec.score_diff_json or "{}")
    except (ValueError, TypeError):
        score_diff = {}
    return {
        "process_id": rec.process_id,
        "process_date": rec.process_date,
        "match_num": rec.match_num,
        "league_name": rec.league_name,
        "home_name": rec.home_name,
        "away_name": rec.away_name,
        "match_date": rec.match_date.strftime("%Y-%m-%d") if rec.match_date else None,
        "match_time": rec.match_time,
        "handicap": float(rec.handicap) if rec.handicap is not None else None,
        "preset_total": float(rec.preset_total) if rec.preset_total is not None else None,
        "is_end": bool(rec.is_end),
        "model_version": rec.model_version,
        "method": rec.method,
        "home_win_prob": float(rec.home_win_prob) if rec.home_win_prob is not None else None,
        "away_win_prob": float(rec.away_win_prob) if rec.away_win_prob is not None else None,
        "handicap_home_prob": float(rec.handicap_home_prob) if rec.handicap_home_prob is not None else None,
        "handicap_away_prob": float(rec.handicap_away_prob) if rec.handicap_away_prob is not None else None,
        "over_prob": float(rec.over_prob) if rec.over_prob is not None else None,
        "under_prob": float(rec.under_prob) if rec.under_prob is not None else None,
        "score_diff": score_diff,
        "pick_sf": rec.pick_sf,
        "pick_rfsf": rec.pick_rfsf,
        "pick_dxf": rec.pick_dxf,
        "pick_sfc": rec.pick_sfc,
        "sample_size": rec.sample_size,
        "calibration_note": rec.calibration_note,
        "updated_at": rec.updated_at.strftime("%Y-%m-%d %H:%M:%S") if rec.updated_at else None,
    }


def list_dates(db: Session) -> List[str]:
    """返回有预测的销售日（倒序）。"""
    rows = (
        db.query(models.JclqPrediction.process_date)
        .distinct()
        .order_by(models.JclqPrediction.process_date.desc())
        .all()
    )
    return [r[0] for r in rows]


def cleanup_old(db: Session, keep_days: int = 7) -> int:
    """删除超过 keep_days 的预测记录。"""
    from datetime import timedelta as _td
    cutoff = (date.today() - _td(days=keep_days)).strftime("%Y-%m-%d")
    try:
        deleted = (
            db.query(models.JclqPrediction)
            .filter(models.JclqPrediction.process_date < cutoff)
            .delete(synchronize_session=False)
        )
        db.commit()
        return int(deleted)
    except Exception as e:  # noqa: BLE001
        db.rollback()
        logger.warning("jclq prediction cleanup failed: %s", e)
        return 0


def _win_option(play: str, pred: models.JclqPrediction) -> Optional[str]:
    """从预测记录取该玩法的建议方向（概率最大项）。"""
    if play == "sf":
        return pred.pick_sf
    if play == "rfsf":
        return pred.pick_rfsf
    if play == "dxf":
        return pred.pick_dxf
    if play == "sfc":
        return pred.pick_sfc
    return None


def _result_opt(play: str, rec: models.JclqMatchOdds) -> Optional[str]:
    """从赛果判定实际命中选项（编码与 _win_option 一致：H/A/O/U + sfc 档位）。"""
    if rec.home_goals is None or rec.away_goals is None:
        return None
    outcome = _match_outcome(
        play, int(rec.home_goals), int(rec.away_goals),
        float(rec.handicap) if rec.handicap is not None else None,
        float(rec.preset_total) if rec.preset_total is not None else None,
    )
    if outcome is None:
        return None
    # _match_outcome 用 "1"/"2"（sf/rfsf/dxf），_win_option 用 "H"/"A"/"O"/"U"
    if play in ("sf", "rfsf"):
        return "H" if outcome == "1" else "A"
    if play == "dxf":
        return "O" if outcome == "1" else "U"
    return outcome  # sfc 档位不变


# 置信度分桶固定边界（下界 0），竞篮置信度集中 0.6~0.95，均分桶前几桶常空、信息量低。
_CONFIDENCE_BINS = [0.6, 0.7, 0.8, 0.9, 1.0]


def _bin_of(conf: float) -> int:
    """置信度映射到桶索引；conf >= 1.0 归最后一桶。"""
    for i, edge in enumerate(_CONFIDENCE_BINS):
        if conf < edge:
            return i
    return len(_CONFIDENCE_BINS) - 1


def _bin_label(i: int) -> str:
    lo = 0.0 if i == 0 else _CONFIDENCE_BINS[i - 1]
    hi = _CONFIDENCE_BINS[i]
    return f"{lo:.1f}-{hi:.1f}"


def _bin_aggregate(rows: List[Dict[str, Any]], min_sample: int) -> Dict[str, Any]:
    """对一组样本行（含 confidence/hit）聚合命中率/置信度/Brier，并标记样本不足。

    rows 元素：{"confidence": float|None, "hit": bool}。
    返回：{"count", "hit_rate", "avg_confidence", "brier", "insufficient"}。
    """
    n = len(rows)
    hits = sum(1 for r in rows if r["hit"])
    confs = [r["confidence"] for r in rows if r.get("confidence") is not None]
    brier = sum((c - (1 if r["hit"] else 0)) ** 2
                for r in rows if r.get("confidence") is not None
                for c in [r["confidence"]])
    return {
        "count": n,
        "hit_rate": round(hits / n, 4) if n else None,
        "avg_confidence": round(sum(confs) / len(confs), 4) if confs else None,
        "brier": round(brier / len(confs), 4) if confs else None,
        "insufficient": n < min_sample,
    }


def backtest_predictions(db: Session, play: str = "sf", days_back: int = 7,
                         window_days: Optional[int] = None,
                         min_sample: int = 10,
                         calibration_bins: int = 5) -> Dict[str, Any]:
    """基于已完赛样本回测预测命中率（分玩法/联赛/置信度三桶聚合）。

    关联 jclq_prediction 与 jclq_match_odds（按 process_id+process_date），
    统计：总样本、有效样本、命中数、命中率、平均置信度、Brier 分数，
    以及按联赛（by_league）、置信度（by_confidence）分桶聚合，含样本量不足标记。
    仅供分析，不构成投注建议。
    """
    from datetime import timedelta as _td
    eff = window_days or days_back
    cutoff = (date.today() - _td(days=eff)).strftime("%Y-%m-%d")

    preds = (
        db.query(models.JclqPrediction)
        .filter(models.JclqPrediction.process_date >= cutoff)
        .all()
    )
    total = 0
    valid = 0
    hits = 0
    conf_sum = 0.0
    brier = 0.0
    walk_off_count = 0
    conf_missing_count = 0
    samples: List[Dict[str, Any]] = []
    league_rows: Dict[str, List[Dict[str, Any]]] = {}
    conf_rows: List[List[Dict[str, Any]]] = [[] for _ in range(len(_CONFIDENCE_BINS))]
    for p in preds:
        if not p.is_end:
            continue
        total += 1
        rec = (
            db.query(models.JclqMatchOdds)
            .filter_by(process_id=p.process_id, process_date=p.process_date)
            .first()
        )
        if rec is None:
            continue
        actual = _result_opt(play, rec)
        pred_opt = _win_option(play, p)
        if actual is None or pred_opt is None:
            # 已完赛但无法判定赛果（让分/大小走盘、sfc 平局），计走盘
            walk_off_count += 1
            continue
        conf = _conf_of(play, p, pred_opt)
        valid += 1
        hit = 1 if actual == pred_opt else 0
        hits += hit
        if conf is not None:
            conf_sum += conf
            # Brier（二元）：(prob - outcome)^2
            brier += (conf - hit) ** 2
        else:
            conf_missing_count += 1
        row = {
            "process_id": p.process_id,
            "process_date": p.process_date,
            "match_num": p.match_num,
            "league_name": p.league_name,
            "home_name": p.home_name,
            "away_name": p.away_name,
            "actual": actual,
            "predicted": pred_opt,
            "hit": bool(hit),
            "confidence": conf,
        }
        samples.append(row)
        league = p.league_name or "未知联赛"
        league_rows.setdefault(league, []).append(row)
        if conf is not None:
            conf_rows[_bin_of(conf)].append(row)
    hit_rate = hits / valid if valid else None
    by_league = [
        {"league_name": lg, **_bin_aggregate(rows, min_sample)}
        for lg, rows in sorted(league_rows.items())
    ]
    by_confidence = [
        {"bin_label": _bin_label(i), **_bin_aggregate(rows, min_sample)}
        for i, rows in enumerate(conf_rows)
    ]
    return {
        "play": play,
        "total": total,
        "valid": valid,
        "hits": hits,
        "hit_rate": round(hit_rate, 4) if hit_rate is not None else None,
        "avg_confidence": round(conf_sum / valid, 4) if valid else None,
        "brier": round(brier / valid, 4) if valid else None,
        "walk_off_count": walk_off_count,
        "conf_missing_count": conf_missing_count,
        "min_sample": min_sample,
        "window_days": eff,
        "calibration_bins": calibration_bins,
        "by_league": by_league,
        "by_confidence": by_confidence,
        "samples": samples[:200],
        "model_version": MODEL_VERSION,
    }


def _conf_of(play: str, pred: models.JclqPrediction, opt: str) -> Optional[float]:
    """取建议方向对应概率作为置信度；对应概率缺失返回 None。"""
    if play == "sf":
        v = pred.home_win_prob if opt == "H" else pred.away_win_prob
    elif play == "rfsf":
        v = pred.handicap_home_prob if opt == "H" else pred.handicap_away_prob
    elif play == "dxf":
        v = pred.over_prob if opt == "O" else pred.under_prob
    elif play == "sfc":
        try:
            sd = json.loads(pred.score_diff_json or "{}")
        except (ValueError, TypeError):
            return None
        return float(sd[opt]) if sd.get(opt) is not None else None
    else:
        return None
    return float(v) if v is not None else None


def summarize_predictions(db: Session, process_date: Optional[str] = None) -> Dict[str, Any]:
    """预测汇总报表：按销售日统计玩法覆盖、均值置信度、校准状态。"""
    q = db.query(models.JclqPrediction)
    if process_date:
        q = q.filter(models.JclqPrediction.process_date == process_date)
    else:
        latest = db.query(func.max(models.JclqPrediction.process_date)).scalar()
        if latest:
            q = q.filter(models.JclqPrediction.process_date == latest)
    recs = q.all()

    total = len(recs)
    by_play: Dict[str, int] = {}
    conf_sum = 0.0
    conf_n = 0
    calibrated_n = 0
    ended_n = 0
    for r in recs:
        if r.pick_sf:
            by_play["sf"] = by_play.get("sf", 0) + 1
        if r.pick_rfsf:
            by_play["rfsf"] = by_play.get("rfsf", 0) + 1
        if r.pick_dxf:
            by_play["dxf"] = by_play.get("dxf", 0) + 1
        if r.pick_sfc:
            by_play["sfc"] = by_play.get("sfc", 0) + 1
        if r.is_end:
            ended_n += 1
        c = _conf_of("sf", r, r.pick_sf) if r.pick_sf else None
        if c is not None:
            conf_sum += c
            conf_n += 1
        if (r.meta_json or "").find('"calibrated": true') >= 0:
            calibrated_n += 1

    return {
        "process_date": process_date or (db.query(func.max(models.JclqPrediction.process_date)).scalar()),
        "total_matches": total,
        "ended_matches": ended_n,
        "play_coverage": by_play,
        "avg_confidence": round(conf_sum / conf_n, 4) if conf_n else None,
        "calibrated_matches": calibrated_n,
        "model_version": MODEL_VERSION,
        "method": METHOD,
        "note": "仅供学习研究与数据分析，不构成投注建议。",
    }
