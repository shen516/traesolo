"""create jclq_team_stats (P2 basketball team attack/defense stats)

Revision ID: 004_jclq_team_stat
Revises: 003_team_stat_source
Create Date: 2026-11-15

竞篮 P2 第二统计源：新增 jclq_team_stats 表，存储 500 fenxi 页面采集的
主客得失分/投篮/三分/罚球/篮板/助攻/失误，以 (match_id_500, team_id, source)
唯一，source 区分数据源（'500_fenxi'），供攻防强度校准（后端计算）。

新表由 models.Base.metadata.create_all 自动创建（启动建表），本迁移面向
已部署库的幂等补建；表已存在（含 create_all 处理过）则跳过。
"""
from typing import Sequence, Union

from alembic import op

revision: str = "004_jclq_team_stat"
down_revision: Union[str, None] = "003_team_stat_source"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "jclq_team_stats"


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
    if _table_exists(bind, TABLE):
        return  # 已创建（含 create_all / ensure_schema 处理过的库）
    from db.models import Base as ModelsBase

    ModelsBase.metadata.tables[TABLE].create(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    if not _table_exists(bind, TABLE):
        return
    op.drop_table(TABLE)
