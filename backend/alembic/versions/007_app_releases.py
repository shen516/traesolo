"""create app_releases table (App 打包版本登记)

Revision ID: 007_app_releases
Revises: 006_stage3_content
Create Date: 2026-12-05

新增 app_releases 表：登记每次 App 发版（版本号、APK 文件名、变更说明），
唯一约束 (version, platform)。新表由 models.Base.metadata.create_all 自动
创建（启动建表），本迁移面向已部署库的幂等补建。
"""
from typing import Sequence, Union

from alembic import op

revision: str = "007_app_releases"
down_revision: Union[str, None] = "006_stage3_content"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ["app_releases"]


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
