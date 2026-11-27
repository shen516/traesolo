"""create content/marketing/sim-pick tables (stage3: experts/news/coupons/simulation_picks)

Revision ID: 006_stage3_content
Revises: 005_team_stat_xg
Create Date: 2026-11-24

阶段3 缺失功能后端：新增 6 张内容/营销/模拟选号表
  - experts               专家（推荐/连中榜，仅供分析展示）
  - expert_recommendations 专家推荐单
  - news_articles         资讯文章（官方信息/分析展示）
  - coupons               优惠券模板（营销展示，不涉及投注金额）
  - user_coupons          用户已领券
  - simulation_picks      模拟选号单（只落此表，绝不写 predictions 表）

新表由 models.Base.metadata.create_all 自动创建（启动建表），本迁移面向
已部署库的幂等补建；表已存在（含 create_all / ensure_schema 处理过）则跳过。
"""
from typing import Sequence, Union

from alembic import op

revision: str = "006_stage3_content"
down_revision: Union[str, None] = "005_team_stat_xg"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = [
    "experts",
    "expert_recommendations",
    "news_articles",
    "coupons",
    "user_coupons",
    "simulation_picks",
]


def _table_exists(bind, table: str) -> bool:
    if bind.dialect.name == "sqlite":
        row = bind.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=:t",
            {"t": table},
        ).fetchone()
        return row is not None
    row = bind.execute(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = DATABASE() AND table_name = :t",
        {"t": table},
    ).fetchone()
    return row is not None


def upgrade() -> None:
    bind = op.get_bind()
    from db.models import Base as ModelsBase

    for table in TABLES:
        if _table_exists(bind, table):
            continue
        ModelsBase.metadata.tables[table].create(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    for table in reversed(TABLES):
        if not _table_exists(bind, table):
            continue
        op.drop_table(table)
