from typing import Sequence, Union
from alembic import op

revision: str = "20261203_0003"
down_revision: Union[str, Sequence[str], None] = "20261203_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'ADMIN';")


def downgrade() -> None:
    pass
