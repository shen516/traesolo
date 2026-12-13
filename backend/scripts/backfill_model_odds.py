"""模型隐含赔率历史回补：对已有预测、尚无模型赔率的赛事批量换算并落库。

幂等、可断点续跑：默认只回补 match_model_odds 缺失的赛事（--all 强制重算），
不重跑预测链路（直接读 predictions 表最新一行的概率 / λ / ρ 换算），成本极低。

产品边界：仅供学习/研究/数据分析，不构成投注建议、禁止赌博引导。

用法：
    python scripts/backfill_model_odds.py               # 回补缺失赛事
    python scripts/backfill_model_odds.py --all         # 全量重算覆盖
    python scripts/backfill_model_odds.py --limit 200   # 每批最多 200 场
    python scripts/backfill_model_odds.py --match-id m1 m2
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from db.database import SessionLocal  # noqa: E402
from db.models import MatchModelOdds, MatchPrediction  # noqa: E402
from services.crud.prediction import PredictionService  # noqa: E402
from services.model_odds_service import save_from_result  # noqa: E402


def _latest_prediction_per_match(db, match_ids=None):
    """每场取最新一条预测（created_at 最大）。"""
    q = db.query(MatchPrediction)
    if match_ids:
        q = q.filter(MatchPrediction.match_id.in_(match_ids))
    rows = q.order_by(
        MatchPrediction.match_id, MatchPrediction.created_at.desc()
    ).all()
    latest = {}
    for row in rows:
        if row.match_id not in latest:
            latest[row.match_id] = row
    return latest


def backfill(db, *, only_missing: bool = True, limit: int | None = None,
             match_ids: list[str] | None = None) -> dict:
    """批量回补。返回统计 dict：total / done / skipped / failed。"""
    stats = {"total": 0, "done": 0, "skipped": 0, "failed": 0}
    latest = _latest_prediction_per_match(db, match_ids)
    stats["total"] = len(latest)

    existing = {
        r[0] for r in db.query(MatchModelOdds.match_id).all()
    } if only_missing else set()

    n = 0
    for match_id, pred in latest.items():
        if limit is not None and n >= limit:
            break
        if only_missing and match_id in existing:
            stats["skipped"] += 1
            continue
        try:
            # to_api_dict 展开 meta（含 lambda_home/away、hyperparams_used）
            result = PredictionService.to_api_dict(pred)
            saved = save_from_result(
                db, match_id, result, pred.model_version or "v5.0.3"
            )
            stats["done" if saved else "skipped"] += 1
        except Exception as e:
            print(f"  [失败] {match_id}: {e}", flush=True)
            db.rollback()
            stats["failed"] += 1
        n += 1
    return stats


def main():
    parser = argparse.ArgumentParser(description="模型隐含赔率历史回补（幂等）")
    parser.add_argument("--all", action="store_true", help="强制全量重算覆盖")
    parser.add_argument("--limit", type=int, default=None, help="每批最多回补场数")
    parser.add_argument("--match-id", nargs="+", default=None, help="指定赛事 id")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        stats = backfill(
            db,
            only_missing=not args.all,
            limit=args.limit,
            match_ids=args.match_id,
        )
    finally:
        db.close()
    print(
        f"回补完成：共 {stats['total']} 场，新增/覆盖 {stats['done']}，"
        f"跳过 {stats['skipped']}，失败 {stats['failed']}"
    )
    return 0 if stats["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
