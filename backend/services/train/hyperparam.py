"""融合权重网格搜索与子模型分量预计算。"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, Tuple


def validation_slice(matches: list, max_n: int = 40) -> list:
    if not matches:
        return []
    n = len(matches)
    take = min(max_n, max(8, n // 5))
    return matches[-take:]


def _predict_xg(ensemble, home_id, away_id, lid, poisson_ha) -> dict:
    """xG 概率预测；按泊松主场选项等比例缩放 xG 主场系数。"""
    x_cfg = (ensemble.config or {}).get("xg") or {}
    base_p = float(((ensemble.config or {}).get("poisson") or {}).get("home_advantage", 1.15)) or 1.15
    base_x = float(x_cfg.get("home_advantage", 1.08))
    ensemble.xg.home_advantage = max(1.0, base_x * (poisson_ha / base_p))
    return ensemble.xg.predict_prob(home_id, away_id, league_id=lid, poisson_model=ensemble.poisson)


def _env_lambda_factor(ensemble, match) -> float:
    """环境 λ 修正因子（与预测侧 ensemble._apply_environment 同口径）。

    天气/草坪/温度为开赛前外生输入（无前视风险）：训练验证分量接入同一
    修正，消除"预测侧修正、训练侧未修正"的口径差异；无环境数据返回 1.0。
    """
    from services.environment_service import EnvironmentService

    factors = EnvironmentService.compute_factors(
        weather=getattr(match, "weather", None),
        pitch_condition=getattr(match, "pitch_condition", None),
        temperature=getattr(match, "temperature", None),
        config=(ensemble.config or {}).get("environment"),
    )
    return float(factors.get("lambda_factor") or 1.0)


def match_model_components(match, ensemble, hyperparams: dict = None, state: dict = None) -> dict:
    """计算单场四子模型概率。

    state 为 walk-forward 历史快照时，ELO 评级/攻防力/联赛场均/xG 状态全部
    取自快照（即仅用该场之前样本形成的状态），避免前视偏差。
    """
    home_id = match.home_team_id
    away_id = match.away_team_id
    if state is not None:
        lid = match.league_id or "UNKNOWN"
        snap_teams = state.get("team_params") or {}
        neutral = {"attack": 1.0, "defense": 1.0, "league": lid}
        home = snap_teams.get(home_id) or neutral
        away = snap_teams.get(away_id) or neutral
        avg = (state.get("league_avg") or {}).get(lid, 2.70)
        snap_ratings = state.get("ratings") or {}
        rating_a = snap_ratings.get(home_id, ensemble.elo.initial_rating)
        rating_b = snap_ratings.get(away_id, ensemble.elo.initial_rating)
    else:
        home = ensemble.team_params.get(home_id) or ensemble._get_team_params(home_id)
        away = ensemble.team_params.get(away_id) or ensemble._get_team_params(away_id)
        lid = match.league_id or home.get("league")
        avg = ensemble.league_avg.get(lid, ensemble.league_avg.get(home.get("league"), 2.70))
        rating_a = ensemble.elo.get_rating(home_id)
        rating_b = ensemble.elo.get_rating(away_id)
    if avg is None or float(avg) <= 0:
        avg = 2.70

    hp = hyperparams or ensemble.get_hyperparams_for_league(lid)
    poisson_ha = float(hp.get("poisson_home_advantage", getattr(ensemble, "home_advantage", 1.15)))
    rho_val = float(hp.get("poisson_rho", 0.0) or 0.0)
    elo_ha = float(hp.get("elo_home_advantage", ensemble.elo.home_advantage))

    lambda_home = ensemble.poisson.calculate_lambda(
        float(home["attack"]), float(away["defense"]), float(avg),
        is_home=True, home_adv=poisson_ha,
    )
    lambda_away = ensemble.poisson.calculate_lambda(
        float(away["attack"]), float(home["defense"]), float(avg),
        is_home=False, home_adv=poisson_ha,
    )
    # P3 环境修正（雨雪/草坪差作用于 λ，与预测侧 ensemble.predict 同口径）
    env_factor = _env_lambda_factor(ensemble, match)
    if env_factor != 1.0:
        lambda_home *= env_factor
        lambda_away *= env_factor
    poisson = ensemble.poisson.predict(lambda_home, lambda_away, rho=rho_val)
    elo = ensemble.elo.predict_prob(
        home_id, away_id,
        rating_a=rating_a,
        rating_b=rating_b,
        home_advantage=elo_ha,
    )
    mc = ensemble.monte_carlo.simulate(lambda_home, lambda_away)

    old_xg_ha = ensemble.xg.home_advantage
    try:
        if state is not None:
            # xG 状态整体替换为快照视图，结束恢复
            saved_team_xg = ensemble.xg.team_xg
            saved_priors = ensemble.xg.league_priors
            ensemble.xg.team_xg = state.get("xg_teams") or {}
            ensemble.xg.league_priors = state.get("xg_priors") or {}
            try:
                xg = _predict_xg(ensemble, home_id, away_id, lid, poisson_ha)
            finally:
                ensemble.xg.team_xg = saved_team_xg
                ensemble.xg.league_priors = saved_priors
        else:
            ensemble._hydrate_xg_from_params(home_id, home, lid)
            ensemble._hydrate_xg_from_params(away_id, away, lid)
            xg = _predict_xg(ensemble, home_id, away_id, lid, poisson_ha)
    finally:
        ensemble.xg.home_advantage = old_xg_ha

    if env_factor != 1.0:
        xg_lh = xg.get("lambda_home")
        xg_la = xg.get("lambda_away")
        if xg_lh is not None and xg_la is not None:
            # xG λ 同乘环境因子后按泊松重建（与预测侧同式），coverage 原样保留
            rebuilt = ensemble.poisson.predict(
                float(xg_lh) * env_factor, float(xg_la) * env_factor, rho=rho_val
            )
            rebuilt["coverage"] = xg.get("coverage")
            xg = rebuilt

    result = {
        "elo": {
            "home": elo["home_win_prob"],
            "draw": elo["draw_prob"],
            "away": elo["away_win_prob"],
        },
        "poisson": {
            "home": poisson["home_win_prob"],
            "draw": poisson.get("draw_prob", 0),
            "away": poisson["away_win_prob"],
        },
        "xg": {
            "home": xg["home_win_prob"],
            "draw": xg.get("draw_prob", 0),
            "away": xg["away_win_prob"],
        },
        "xg_coverage": float(xg.get("coverage") or 0),
        "monte_carlo": {
            "home": mc["home_win_prob"],
            "draw": mc["draw_prob"],
            "away": mc["away_win_prob"],
        },
        "league_id": lid,
        # Phase C 分场景离线评估需要按队伍累计历史样本量（无前视计数）
        "home_team_id": home_id,
        "away_team_id": away_id,
    }
    # 市场路：赔率赛前已知，无前视风险；无赔率场不写 market 键（blend 时回退）
    if getattr(ensemble, "market_odds_enabled", True):
        try:
            from services.odds_analysis import market_probs_from_match
            market = market_probs_from_match(match)
            if market:
                result["market"] = market
        except Exception:
            pass
    return result


def precompute_components(matches: list, ensemble, hyperparams: dict = None) -> list:
    """预计算各子模型概率，网格搜索时只做加权，避免重复蒙特卡洛。"""
    from services.eval_metrics import decay_weight

    cache = []
    old_sims = ensemble.monte_carlo.simulations
    ensemble.monte_carlo.simulations = min(old_sims, 2000)
    td = getattr(ensemble, "time_decay", {}) or {}
    ref_date = matches[-1].match_date if matches else date.today()
    try:
        for match in matches:
            home_goals = match.home_goals
            away_goals = match.away_goals
            if home_goals is None or away_goals is None:
                continue
            actual = "home" if home_goals > away_goals else ("away" if home_goals < away_goals else "draw")
            try:
                comps = match_model_components(match, ensemble, hyperparams=hyperparams)
                if not comps:
                    continue
                comps["actual"] = actual
                comps["match_date"] = match.match_date
                comps["sample_weight"] = decay_weight(
                    match.match_date,
                    ref_date=ref_date,
                    half_life_days=float(td.get("half_life_days", 180) or 180),
                    enabled=bool(td.get("enabled", True)),
                )
                cache.append(comps)
            except Exception:
                continue
    finally:
        ensemble.monte_carlo.simulations = old_sims
    return cache


def precompute_components_walk_forward(
    matches: list,
    val_matches: list,
    ensemble,
    poisson_ha_options: list,
    per_match_team: dict = None,
) -> dict:
    """Walk-forward 重放：验证场分量仅依赖该场之前样本形成的状态（无前视验证）。

    消除旧实现两类前视偏差：
    1. ELO 终盘评分：验证场曾用包含自身在内的全量重放评级；
    2. 攻防力/xG 全量聚合：验证场自身进球/射门曾进入其预测参数。

    matches 需按时间升序；val_matches 中不在 matches 或无比分的场次被忽略。
    per_match_team 为 {(match_id, str(team_id)): {shots, sot, ...}}（可空）。
    poisson_ha_options 元素为 float（仅泊松主场优势，rho=0，与旧行为一致）
    或 (home_advantage, rho) 元组（含 Dixon-Coles 低分修正）。
    返回 {option_index: {match_id: comps}}，comps 与 precompute_components 条目同构。
    """
    from services.eval_metrics import decay_weight
    from models.xg_model import XGModel

    if not matches or not poisson_ha_options:
        return {}
    match_by_id = {m.id: m for m in matches}
    val_list = [
        m for m in val_matches
        if m.id in match_by_id and m.home_goals is not None and m.away_goals is not None
    ]
    if not val_list:
        return {}

    td = getattr(ensemble, "time_decay", {}) or {}
    decay_on = bool(td.get("enabled", True))
    half_life = float(td.get("half_life_days", 180) or 180)
    ref_date = matches[-1].match_date

    # —— 重放状态（与训练聚合口径一致）——
    ratings: dict = {}
    team_stats: dict = {}
    league_stats: dict = {}
    xg_team_agg: dict = {}
    xg_league_tot: dict = {}
    caches = {i: {} for i in range(len(poisson_ha_options))}
    val_ids = {m.id for m in val_list}

    def _league_avg(lid):
        s = league_stats.get(lid)
        if not s or s["total_matches"] <= 0:
            return 2.70
        return s["total_goals"] / s["total_matches"]

    def _team_params(tid, lid):
        s = team_stats.get(tid)
        if not s:
            return {"attack": 1.0, "defense": 1.0, "league": lid}
        avg_goals = _league_avg(s["league"]) or 2.70
        if avg_goals <= 0:
            avg_goals = 2.70
        half_avg = avg_goals / 2
        home_attack = away_attack = home_defense = away_defense = 1.0
        if s["home_matches"] > 0:
            home_attack = (s["home_goals"] / s["home_matches"]) / half_avg
            home_defense = (s["home_conceded"] / s["home_matches"]) / half_avg
        if s["away_matches"] > 0:
            away_attack = (s["away_goals"] / s["away_matches"]) / half_avg
            away_defense = (s["away_conceded"] / s["away_matches"]) / half_avg
        attack = max(0.5, min(2.0, (home_attack + away_attack) / 2))
        defense = max(0.5, min(2.0, (home_defense + away_defense) / 2))
        return {"attack": round(attack, 2), "defense": round(defense, 2), "league": s["league"]}

    def _xg_league_prior(lid):
        tot = xg_league_tot.get(lid)
        if not tot or not tot["match_ids"]:
            return None
        prior_shot = float(ensemble.xg.prior_xg_per_shot)
        prior_sot = float(ensemble.xg.prior_xg_per_sot)
        n_m = len(tot["match_ids"])
        xps = (tot["goals"] / tot["shots"]) if tot["shots"] > 0 else prior_shot
        xpso = (tot["goals"] / tot["sot"]) if tot["sot"] > 0 else prior_sot
        xps = max(0.05, min(0.25, float(xps)))
        xpso = max(0.15, min(0.55, float(xpso)))
        xg_for_avg = max(
            0.6,
            min(2.5, 0.4 * (tot["shots"] / n_m) * xps + 0.6 * (tot["sot"] / n_m) * xpso),
        )
        return {
            "xg_per_shot": round(xps, 4),
            "xg_per_sot": round(xpso, 4),
            "xg_for_avg": round(xg_for_avg, 3),
            "shots_pg": round(tot["shots"] / n_m, 2),
            "sot_pg": round(tot["sot"] / n_m, 2),
            "matches": n_m,
        }

    def _xg_team_params(tid, lid):
        agg = xg_team_agg.get(str(tid))
        if not agg or not agg["matches"]:
            return None
        n = int(agg["matches"])
        prior = _xg_league_prior(agg["league"] or lid) or {}
        xg_for = sum(agg["xg_for"]) / len(agg["xg_for"]) if agg["xg_for"] else 1.35
        if agg["xg_against"]:
            xg_against = sum(agg["xg_against"]) / len(agg["xg_against"])
        else:
            xg_against = float(prior.get("xg_for_avg", 1.35))
        return {
            "xg_for": round(max(0.4, min(3.5, xg_for)), 3),
            "xg_against": round(max(0.4, min(3.5, xg_against)), 3),
            "shots_pg": round(agg["shots"] / n, 2),
            "sot_pg": round(agg["sot"] / n, 2),
            "matches": n,
            "xg_matches": n,
            "league": agg["league"],
        }

    old_sims = ensemble.monte_carlo.simulations
    ensemble.monte_carlo.simulations = min(old_sims, 2000)
    try:
        for match in matches:
            hg, ag = match.home_goals, match.away_goals
            if hg is None or ag is None:
                continue
            home_id, away_id = match.home_team_id, match.away_team_id
            if not home_id or not away_id:
                continue
            lid = match.league_id or "UNKNOWN"
            league_hp = ensemble.get_hyperparams_for_league(lid)

            # —— 验证场：先预测（仅用折前状态），后更新 ——
            if match.id in val_ids:
                state = {
                    "ratings": ratings,
                    "team_params": {
                        home_id: _team_params(home_id, lid),
                        away_id: _team_params(away_id, lid),
                    },
                    "league_avg": {lid: _league_avg(lid)},
                    "xg_teams": {},
                    "xg_priors": {},
                }
                hp_entry = _xg_team_params(home_id, lid)
                if hp_entry:
                    state["xg_teams"][str(home_id)] = hp_entry
                ap_entry = _xg_team_params(away_id, lid)
                if ap_entry:
                    state["xg_teams"][str(away_id)] = ap_entry
                prior = _xg_league_prior(lid)
                if prior:
                    state["xg_priors"][lid] = prior
                actual = "home" if hg > ag else ("away" if hg < ag else "draw")
                sample_w = decay_weight(
                    match.match_date, ref_date=ref_date,
                    half_life_days=half_life, enabled=decay_on,
                )
                for i, opt in enumerate(poisson_ha_options):
                    try:
                        if isinstance(opt, (tuple, list)) and len(opt) >= 2:
                            p_ha, rho_opt = float(opt[0]), float(opt[1])
                        else:
                            p_ha, rho_opt = float(opt), 0.0
                        hp = {
                            **league_hp,
                            "poisson_home_advantage": p_ha,
                            "poisson_rho": rho_opt,
                        }
                        comps = match_model_components(match, ensemble, hyperparams=hp, state=state)
                        if not comps:
                            continue
                        comps["actual"] = actual
                        comps["match_date"] = match.match_date
                        comps["sample_weight"] = sample_w
                        caches[i][match.id] = comps
                    except Exception:
                        continue

            # —— 用本场更新重放状态 ——
            w = decay_weight(
                match.match_date, ref_date=ref_date,
                half_life_days=half_life, enabled=decay_on,
            )
            hg_i, ag_i = int(hg or 0), int(ag or 0)

            ls = league_stats.setdefault(lid, {"total_matches": 0.0, "total_goals": 0.0})
            ls["total_matches"] += w
            ls["total_goals"] += w * (hg_i + ag_i)

            for team_id, goals_scored, goals_conceded, is_home in (
                (home_id, hg_i, ag_i, True),
                (away_id, ag_i, hg_i, False),
            ):
                st = team_stats.setdefault(team_id, {
                    "home_matches": 0.0, "away_matches": 0.0,
                    "home_goals": 0.0, "away_goals": 0.0,
                    "home_conceded": 0.0, "away_conceded": 0.0,
                    "league": lid,
                })
                if is_home:
                    st["home_matches"] += w
                    st["home_goals"] += w * goals_scored
                    st["home_conceded"] += w * goals_conceded
                else:
                    st["away_matches"] += w
                    st["away_goals"] += w * goals_scored
                    st["away_conceded"] += w * goals_conceded

            # 冷启动：此时 ensemble.elo.ratings 已被本轮 train_elo_model 覆盖为
            # 含验证场的终盘评级，若作初值会重新引入前视，故统一取 initial_rating。
            if home_id not in ratings:
                ratings[home_id] = float(ensemble.elo.initial_rating)
            if away_id not in ratings:
                ratings[away_id] = float(ensemble.elo.initial_rating)
            ensemble.elo.update_match(
                ratings, home_id, away_id, hg_i, ag_i,
                k_factor=float(league_hp.get("elo_k", ensemble.elo.k)),
                home_advantage=float(league_hp.get("elo_home_advantage", ensemble.elo.home_advantage)),
            )

            # xG 累计（有射门数据才更新；该场 xG 用折前联赛先验折算）
            if per_match_team:
                hs = per_match_team.get((match.id, str(home_id)))
                as_ = per_match_team.get((match.id, str(away_id)))
                if hs or as_:
                    prior = _xg_league_prior(lid) or {}
                    xps = float(prior.get("xg_per_shot", ensemble.xg.prior_xg_per_shot))
                    xpso = float(prior.get("xg_per_sot", ensemble.xg.prior_xg_per_sot))
                    home_xg = (
                        XGModel.match_team_xg_from_shots(hs["shots"], hs["sot"], xps, xpso)
                        if hs else None
                    )
                    away_xg = (
                        XGModel.match_team_xg_from_shots(as_["shots"], as_["sot"], xps, xpso)
                        if as_ else None
                    )
                    tot = xg_league_tot.setdefault(
                        lid, {"shots": 0, "sot": 0, "goals": 0, "match_ids": set()}
                    )

                    def _push(tid, s, xg_for, xg_against, _lid=lid):
                        agg = xg_team_agg.setdefault(str(tid), {
                            "xg_for": [], "xg_against": [],
                            "shots": 0, "sot": 0, "matches": 0, "league": _lid,
                        })
                        agg["xg_for"].append(xg_for)
                        agg["shots"] += int(s["shots"] or 0)
                        agg["sot"] += int(s["sot"] or 0)
                        agg["matches"] += 1
                        if xg_against is not None:
                            agg["xg_against"].append(xg_against)

                    if hs:
                        _push(home_id, hs, home_xg, away_xg)
                        tot["shots"] += int(hs["shots"] or 0)
                        tot["sot"] += int(hs["sot"] or 0)
                        tot["goals"] += hg_i
                    if as_:
                        _push(away_id, as_, away_xg, home_xg)
                        tot["shots"] += int(as_["shots"] or 0)
                        tot["sot"] += int(as_["sot"] or 0)
                        tot["goals"] += ag_i
                    tot["match_ids"].add(match.id)
    finally:
        ensemble.monte_carlo.simulations = old_sims
    return caches


def grid_search_weights(
    cache: list,
    weight_options: list,
    ensemble=None,
) -> Tuple[Dict[str, float], float, Dict[str, Any]]:
    from services.eval_metrics import (
        average_metrics,
        is_better,
        score_cache,
        walk_forward_slices,
    )

    if ensemble is None:
        from services.ensemble_registry import get_ensemble
        ensemble = get_ensemble()

    ev = getattr(ensemble, "evaluation", {}) or {}
    primary = str(ev.get("primary_metric") or "brier").lower()
    folds = int(ev.get("walk_forward_folds") or 3)
    bins = int(ev.get("calibration_bins") or 5)
    max_mc = float(getattr(ensemble, "max_monte_carlo_weight", 0.28) or 0.28)
    min_mc = float(getattr(ensemble, "min_monte_carlo_weight", 0.05) or 0.05)
    # 市场路权重候选：缓存含 market 分量才搜索非零值
    has_market = any(c.get("market") for c in cache) if cache else False
    if has_market and getattr(ensemble, "market_odds_enabled", True):
        market_options = [
            float(x) for x in (
                getattr(ensemble, "market_weight_options", None) or [0.0, 0.10, 0.20, 0.30, 0.40]
            )
        ]
    else:
        market_options = [0.0]

    best_weights = ensemble._normalize_weights(
        {"elo": 0.30, "poisson": 0.30, "xg": 0.22, "monte_carlo": 0.18}
    )
    best_metrics = {"n": 0, "accuracy": -1.0, "brier": 9e9}
    if not cache:
        return best_weights, 0.0, best_metrics

    slices = walk_forward_slices(cache, folds=folds)

    for elo_w in weight_options:
        for poisson_w in weight_options:
            for xg_w in weight_options:
                for market_w in market_options:
                    mc_w = 1.0 - elo_w - poisson_w - xg_w - market_w
                    if mc_w < min_mc - 1e-9 or mc_w > max_mc + 1e-9:
                        continue
                    temp = {
                        "elo": elo_w,
                        "poisson": poisson_w,
                        "xg": xg_w,
                        "monte_carlo": mc_w,
                        "market": market_w,
                    }
                    temp = ensemble._normalize_weights(temp)
                    fold_metrics = [
                        score_cache(sl, temp, calibration_bins=bins) for sl in slices
                    ]
                    metrics = average_metrics(fold_metrics)
                    if is_better(metrics, best_metrics, primary=primary):
                        best_metrics = metrics
                        best_weights = temp

    final_metrics = score_cache(cache, best_weights, calibration_bins=bins)
    final_metrics["folds"] = best_metrics.get("folds") or len(slices)
    final_metrics["primary_metric"] = primary
    return best_weights, float(final_metrics.get("accuracy") or 0), final_metrics


def score_weights(cache: list, weights: dict) -> float:
    from services.eval_metrics import score_cache
    return float(score_cache(cache, weights).get("accuracy") or 0)


def validate_weights(weights: dict, matches: list, ensemble, db=None) -> float:
    """兼容旧调用：预计算后评分。"""
    cache = precompute_components(matches, ensemble)
    return score_weights(cache, weights)
