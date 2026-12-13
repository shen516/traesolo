"""create match_model_odds table (模型隐含赔率)

Revision ID: 009_model_odds
Revises: 008_prediction_scenario
Create Date: 2026-12-12

模型隐含赔率（公平赔率 = 1/概率，去水）：由融合预测概率与比分矩阵换算，
与市场赔率做研究对照。仅供学习/研究/数据分析，不构成投注建议。
启动时 create_all 会自动建表；本迁移为生产 MySQL 提供同样结构，幂等。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "009_model_odds"
down_revision: Union[str, None] = "008_prediction_scenario"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "match_model_odds"


def _table_exists(bind) -> bool:
    insp = sa.inspect(bind)
    return TABLE in insp.get_table_names()


def upgrade() -> None:
    bind = op.get_bind()
    if _table_exists(bind):
        return
    op.create_table(
        TABLE,
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("match_id", sa.String(50), sa.ForeignKey("matches.id"),
                  nullable=False, unique=True),
        sa.Column("model_version", sa.String(20)),
        sa.Column("wdl_json", sa.Text),
        sa.Column("totals_json", sa.Text),
        sa.Column("scores_json", sa.Text),
        sa.Column("created_at", sa.TIMESTAMP, server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP, server_default=sa.func.now()),
    )


def downgrade() -> None:
    bind = op.get_bind()
    if _table_exists(bind):
        op.drop_table(TABLE)
