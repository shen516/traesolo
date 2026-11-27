"""match_team_stats unique key includes source (dual-source rows)

Revision ID: 003_team_stat_source
Revises: 002_hspf_parlay
Create Date: 2026-11-14

P2 第二统计源：uq_match_team_stat 从 (match_id, team_id) 改为
(match_id, team_id, source)，使 ESPN 与 500_fenxi 双源行同场同队并存，
供数据质量看板双源一致率交叉校验；xG 训练球员行优先、500 行兜底，
双行不影响训练结果。

约束放宽（键变多列）不产生新冲突，安全。
MySQL 用单条 ALTER（DDL 隐式提交，原子）；SQLite 分步重建。
ensure_schema 的 _ensure_team_stat_source_uq 提供同样的幂等补齐，
先经 ensure_schema 处理过的库，本迁移自动跳过。
"""
import re
from typing import Sequence, Union

from alembic import op

revision: str = "003_team_stat_source"
down_revision: Union[str, None] = "002_hspf_parlay"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "match_team_stats"
UQ_NAME = "uq_match_team_stat"
_COLS = (
    "id, match_id, team_id, is_home, shots, shots_on_target, "
    "possession, corners, source, created_at, updated_at"
)


def _uq_columns(bind) -> list[str]:
    """返回当前 uq_match_team_stat 的列（不存在/无法识别时返回 []）。

    MySQL 走 information_schema；SQLite 内联 UNIQUE 不以约束名建索引，
    从建表 DDL 的 CONSTRAINT ... UNIQUE(...) 提取。
    """
    if bind.dialect.name == "sqlite":
        row = bind.execute(
            f"SELECT sql FROM sqlite_master WHERE type='table' AND name='{TABLE}'"
        ).fetchone()
        ddl = (row[0] or "") if row else ""
        m = re.search(rf"CONSTRAINT\s+{UQ_NAME}\s+UNIQUE\s*\(([^)]*)\)", ddl, re.I)
        if not m:
            return []
        return [c.strip().strip("`\"' ") for c in m.group(1).split(",")]
    rows = bind.execute(
        """
        SELECT column_name FROM information_schema.statistics
        WHERE table_schema = DATABASE()
          AND table_name = %s AND index_name = %s
        ORDER BY seq_in_index
        """,
        (TABLE, UQ_NAME),
    ).fetchall()
    return [r[0] for r in rows]


def upgrade() -> None:
    bind = op.get_bind()
    if "source" in _uq_columns(bind):
        return  # 已应用（含经 ensure_schema 补齐的库）
    if bind.dialect.name == "sqlite":
        # SQLite 无 ALTER 约束能力：分步重建（pysqlite DDL 隐式提交，无法整体回滚）
        op.execute(f"DROP TABLE IF EXISTS {TABLE}_old")
        op.execute(f"ALTER TABLE {TABLE} RENAME TO {TABLE}_old")
        from db.models import Base as ModelsBase

        ModelsBase.metadata.tables[TABLE].create(bind=bind)
        op.execute(f"INSERT INTO {TABLE} ({_COLS}) SELECT {_COLS} FROM {TABLE}_old")
        op.execute(f"DROP TABLE {TABLE}_old")
    else:
        # MySQL：单条 ALTER 保证原子性
        op.execute(
            f"ALTER TABLE {TABLE} "
            f"DROP INDEX {UQ_NAME}, "
            f"ADD CONSTRAINT {UQ_NAME} UNIQUE (match_id, team_id, source)"
        )


def downgrade() -> None:
    bind = op.get_bind()
    if "source" not in _uq_columns(bind):
        return
    # 收紧前需先清理同场同队的双源行（保留最早一行），否则约束加不上
    if bind.dialect.name == "sqlite":
        op.execute(
            f"DELETE FROM {TABLE} WHERE id NOT IN "
            f"(SELECT MIN(id) FROM {TABLE} GROUP BY match_id, team_id)"
        )
        op.execute(f"DROP INDEX IF EXISTS sqlite_autoindex_{TABLE}_1")
        op.execute(
            f"CREATE UNIQUE INDEX {UQ_NAME} ON {TABLE} (match_id, team_id)"
        )
    else:
        op.execute(
            f"DELETE t FROM {TABLE} t "
            f"JOIN {TABLE} d ON t.match_id=d.match_id AND t.team_id=d.team_id "
            f"AND t.id > d.id"
        )
        op.execute(f"ALTER TABLE {TABLE} DROP INDEX {UQ_NAME}")
        op.execute(
            f"ALTER TABLE {TABLE} ADD CONSTRAINT {UQ_NAME} UNIQUE (match_id, team_id)"
        )
