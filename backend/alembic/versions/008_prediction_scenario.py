"""match_predictions add scenario / shadow_weights columns (Phase A shadow mode)

Revision ID: 008_prediction_scenario
Revises: 007_app_releases
Create Date: 2026-12-12

数据场景自适应 Phase A（影子模式）：match_predictions 新增
- scenario：数据场景标签（S0~S5，可空）；
- shadow_weights：影子对比权重 JSON（可空）。

两者只落库观测、不参与真实融合权重与概率输出。
列可空（NULL），不影响既有行；ensure_schema 的 _add_columns("match_predictions")
提供同样的幂等补齐，先经 ensure_schema 处理过的库本迁移自动跳过。
MySQL 用单条 ALTER（DDL 隐式提交，原子）；SQLite 3.35+ 支持 ADD COLUMN。
"""
from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "008_prediction_scenario"
down_revision: Union[str, None] = "007_app_releases"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "match_predictions"
COLUMNS = {
    "scenario": "VARCHAR(10)",
    "shadow_weights": "TEXT",
}


def _existing_columns(bind, table: str) -> set:
    if bind.dialect.name == "sqlite":
        rows = bind.execute(
            text(f"SELECT name FROM pragma_table_info('{table}')")
        ).fetchall()
        return {r[0] for r in rows}
    rows = bind.execute(
        text("SELECT column_name FROM information_schema.columns "
             "WHERE table_schema = DATABASE() AND table_name = :t"),
        {"t": table},
    ).fetchall()
    return {r[0] for r in rows}


def upgrade() -> None:
    bind = op.get_bind()
    existing = _existing_columns(bind, TABLE)
    missing = {name: typedef for name, typedef in COLUMNS.items() if name not in existing}
    if not missing:
        return  # 已应用（含经 ensure_schema 补齐的库）
    for name, typedef in missing.items():
        op.execute(f"ALTER TABLE {TABLE} ADD COLUMN {name} {typedef} NULL")


def downgrade() -> None:
    bind = op.get_bind()
    existing = _existing_columns(bind, TABLE)
    for name in COLUMNS:
        if name in existing:
            op.execute(f"ALTER TABLE {TABLE} DROP COLUMN {name}")
