"""P3 滚动窗口深化回归：折数记账修复。

train_ensemble_model 的全局 EMA 重评分用不含 folds 的 score_cache 结果
整体覆盖 best_global_metrics，导致 evaluation.global_folds 误记 1
（训练快照 walk_forward_folds 随之记 1）——实际网格选择用的是多折时间片。
修复后在重评分前捕获选择阶段实际折数。
"""
from datetime import date, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import services.ensemble_registry as registry
from db.models import Base as ModelsBase
from models.ensemble import EnsembleModel
from services.eval_metrics import walk_forward_slices
from services.train.executor import train_ensemble_model


class PlainMatch:
    """轻量比赛对象（无环境字段）。"""

    def __init__(self, id, home, away, hg, ag, d):
        self.id = id
        self.home_team_id = home
        self.away_team_id = away
        self.home_goals = hg
        self.away_goals = ag
        self.league_id = "EPL"
        self.match_date = d


def _synthetic_matches(n=80):
    teams = ["MCI", "MUN", "LIV", "CHE"]
    d0 = date(2026, 1, 1)
    out = []
    for i in range(n):
        home = teams[i % 4]
        away = teams[(i + 2) % 4]
        out.append(PlainMatch(
            i + 1, home, away, i % 4, (i + 1) % 4, d0 + timedelta(days=i),
        ))
    return out


@pytest.fixture
def db_session():
    engine = create_engine("sqlite://")
    ModelsBase.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    yield s
    s.close()
    engine.dispose()


def test_walk_forward_slices_threshold():
    """折切分阈值：缓存 < folds*4 退化为单折（小样本设计），≥12 才切 3 折。"""
    def cache(n):
        return [{"match_date": date(2026, 1, 1) + timedelta(days=i)} for i in range(n)]

    assert len(walk_forward_slices(cache(11), folds=3)) == 1
    assert len(walk_forward_slices(cache(12), folds=3)) == 3


def test_train_ensemble_records_actual_global_folds(db_session, monkeypatch):
    """EMA 重评分不再抹掉折数：global_folds 记选择阶段实际折数（3 折）。"""
    ensemble = EnsembleModel(config_path=None)
    monkeypatch.setattr(ensemble, "hyperparam_options", {
        "poisson_home_advantage": [1.15], "poisson_rho": [0.0],
    })
    monkeypatch.setattr(registry, "get_ensemble", lambda: ensemble)

    result = train_ensemble_model(db_session, _synthetic_matches())

    ev = result["evaluation"]
    assert result["global_validation_matches"] >= 12
    # 修复前：EMA 重评分覆盖 metrics 后 folds 丢失 → 此处为 1
    assert ev["global_folds"] == 3
    assert ev["walk_forward_folds"] == 3
