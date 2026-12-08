"""companies keyed by CIK or LEI, with a reporting currency

Renames cik -> company_id (wide enough for a 20-character LEI) in companies and financial_facts,
adds companies.id_scheme and companies.currency, and widens accession for ESEF filing ids.
Existing rows are all SEC filers, which ingestion only accepted in USD.

Revision ID: 7c1e4a9b2d10
Revises: 515533d346be
Create Date: 2026-12-09 10:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '7c1e4a9b2d10'
down_revision: Union[str, Sequence[str], None] = '515533d346be'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # the foreign key and unique constraint follow a renamed column on their own in Postgres
    op.alter_column('companies', 'cik', new_column_name='company_id', type_=sa.String(20))
    op.alter_column('financial_facts', 'cik', new_column_name='company_id', type_=sa.String(20))
    op.alter_column('financial_facts', 'accession', type_=sa.String(64))
    # server defaults fill the existing (SEC, USD-only) rows, then go: new rows must say what they are
    op.add_column('companies', sa.Column('id_scheme', sa.String(3), nullable=False, server_default='CIK'))
    op.add_column('companies', sa.Column('currency', sa.String(3), nullable=False, server_default='USD'))
    op.alter_column('companies', 'id_scheme', server_default=None)
    op.alter_column('companies', 'currency', server_default=None)
    op.create_check_constraint('ck_companies_id_scheme', 'companies', "id_scheme IN ('CIK', 'LEI')")
    op.create_check_constraint('ck_companies_currency_iso', 'companies', "currency ~ '^[A-Z]{3}$'")


def downgrade() -> None:
    # refuses (rather than truncates) if LEI companies or long ESEF ids are stored: delete those first
    op.drop_constraint('ck_companies_currency_iso', 'companies', type_='check')
    op.drop_constraint('ck_companies_id_scheme', 'companies', type_='check')
    op.drop_column('companies', 'currency')
    op.drop_column('companies', 'id_scheme')
    op.alter_column('financial_facts', 'accession', type_=sa.String(32))
    op.alter_column('financial_facts', 'company_id', new_column_name='cik', type_=sa.String(10))
    op.alter_column('companies', 'company_id', new_column_name='cik', type_=sa.String(10))
