"""match_team_stats add xg column (Understat real xG)

Revision ID: 005_team_stat_xg
Revises: 004_jclq_team_stat
Create Date: 2026-11-15

位置级 xG 正式接入（预建骨架）：match_team_stats 新增 xg 列，
存储 Understat league 页 datesData JSON 解析出的全季比赛级真实 xG，
None 表示无真实 xG，调用方回退平坦先验（不参与融合）。

列可空（NULL），无数据源时不影响既有行；ensure_schema 的
_ensure_team_stat_xg 提供同样的幂等补齐，先经 ensure_schema 处理过的库，
本迁移自动跳过。
MySQL 用单条 ALTER（DDL 隐式提交，原子）；SQLite 3.35+ 同样支持
ADD COLUMN，无需分步重建。
"""
from typing import Sequence, Union

from alembic import op

revision: str = "005_team_stat_xg"
down_revision: Union[str, None] = "004_jclq_team_stat"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "match_team_stats"
COLUMN = "xg"
TYPEDEF = "DECIMAL(5,3)"


def _column_exists(bind, table: str, column: str) -> bool:
    if bind.dialect.name == "sqlite":
        row = bind.execute(
            f"SELECT COUNT(*) FROM pragma_table_info('{table}') WHERE name = :c",
            {"c": column},
        ).fetchone()
        return bool(row and row[0])
    row = bind.execute(
        "SELECT COUNT(*) FROM information_schema.columns "
        "WHERE table_schema = DATABASE() AND table_name = :t AND column_name = :c",
        {"t": table, "c": column},
    ).fetchone()
    return bool(row and row[0])


def upgrade() -> None:
    bind = op.get_bind()
    if _column_exists(bind, TABLE, COLUMN):
        return  # 已应用（含经 ensure_schema 补齐的库）
    op.execute(f"ALTER TABLE {TABLE} ADD COLUMN {COLUMN} {TYPEDEF}")


def downgrade() -> None:
    bind = op.get_bind()
    if not _column_exists(bind, TABLE, COLUMN):
        return
    if bind.dialect.name == "sqlite":
        # SQLite 3.35+ 支持 DROP COLUMN
        op.execute(f"ALTER TABLE {TABLE} DROP COLUMN {COLUMN}")
    else:
        op.execute(f"ALTER TABLE {TABLE} DROP COLUMN {COLUMN}")
