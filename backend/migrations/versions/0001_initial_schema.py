"""Initial GoldPAS RWA schema.

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-26
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "roles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_roles_name", "roles", ["name"])

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("wallet_address", sa.String(length=64), nullable=True),
        sa.Column("cnic", sa.String(length=32), nullable=True),
        sa.Column("iban", sa.String(length=64), nullable=True),
        sa.Column("kyc_status", sa.String(length=32), nullable=False),
        sa.Column("kyc_doc_path", sa.String(length=512), nullable=True),
        sa.Column("kyc_doc_hash", sa.String(length=128), nullable=True),
        sa.Column("kyc_reviewed_by", sa.Integer(), nullable=True),
        sa.Column("kyc_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("kyc_tx_hash", sa.String(length=128), nullable=True),
        sa.Column("is_frozen", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["kyc_reviewed_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
        sa.UniqueConstraint("wallet_address"),
    )
    op.create_index("ix_users_email", "users", ["email"])
    op.create_index("ix_users_wallet_address", "users", ["wallet_address"])

    op.create_table(
        "vaults",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("custodian", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )

    op.create_table(
        "refiners",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("country", sa.String(length=100), nullable=False),
        sa.Column("lbma_accredited", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )

    op.create_table(
        "purities",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("karat", sa.String(length=16), nullable=False),
        sa.Column("fineness_bps", sa.Integer(), nullable=False),
        sa.Column("is_mintable", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )

    op.create_table(
        "banks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("swift_code", sa.String(length=32), nullable=False),
        sa.Column("is_islamic", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )

    op.create_table(
        "gold_price_rates",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("pkr_per_gram", sa.Numeric(18, 2), nullable=False),
        sa.Column("source", sa.String(length=128), nullable=False),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "system_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
        sa.Column("actor_email", sa.String(length=255), nullable=True),
        sa.Column("action", sa.String(length=128), nullable=False),
        sa.Column("module", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=True),
        sa.Column("entity_id", sa.String(length=64), nullable=True),
        sa.Column("tx_hash", sa.String(length=128), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_system_logs_action", "system_logs", ["action"])
    op.create_index("ix_system_logs_module", "system_logs", ["module"])
    op.create_index("ix_system_logs_tx_hash", "system_logs", ["tx_hash"])
    op.create_index("ix_system_logs_created_at", "system_logs", ["created_at"])

    op.create_table(
        "workflow_tasks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("action_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("maker_user_id", sa.Integer(), nullable=False),
        sa.Column("checker_user_id", sa.Integer(), nullable=True),
        sa.Column("maker_notes", sa.Text(), nullable=True),
        sa.Column("checker_notes", sa.Text(), nullable=True),
        sa.Column("payload_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["checker_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["maker_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_workflow_tasks_entity_type", "workflow_tasks", ["entity_type"])
    op.create_index("ix_workflow_tasks_entity_id", "workflow_tasks", ["entity_id"])
    op.create_index("ix_workflow_tasks_status", "workflow_tasks", ["status"])

    op.create_table(
        "gold_bars",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("serial_number", sa.String(length=128), nullable=False),
        sa.Column("vault_id", sa.Integer(), nullable=False),
        sa.Column("refiner_id", sa.Integer(), nullable=False),
        sa.Column("purity_id", sa.Integer(), nullable=False),
        sa.Column("gross_weight_grams", sa.Numeric(18, 4), nullable=False),
        sa.Column("fine_weight_grams", sa.Numeric(18, 4), nullable=False),
        sa.Column("assay_doc_path", sa.String(length=512), nullable=True),
        sa.Column("assay_doc_hash", sa.String(length=128), nullable=False),
        sa.Column("is_encumbered", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("registered_by", sa.Integer(), nullable=False),
        sa.Column("verified_by", sa.Integer(), nullable=True),
        sa.Column("onchain_bar_id", sa.String(length=128), nullable=True),
        sa.Column("tx_hash", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["purity_id"], ["purities.id"]),
        sa.ForeignKeyConstraint(["refiner_id"], ["refiners.id"]),
        sa.ForeignKeyConstraint(["registered_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["vault_id"], ["vaults.id"]),
        sa.ForeignKeyConstraint(["verified_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("serial_number"),
    )
    op.create_index("ix_gold_bars_serial_number", "gold_bars", ["serial_number"])
    op.create_index("ix_gold_bars_status", "gold_bars", ["status"])

    op.create_table(
        "mint_records",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("gold_bar_id", sa.Integer(), nullable=False),
        sa.Column("recipient_wallet", sa.String(length=64), nullable=False),
        sa.Column("minted_grams", sa.Numeric(18, 4), nullable=False),
        sa.Column("igld_amount_wei", sa.Numeric(38, 0), nullable=False),
        sa.Column("minted_by", sa.Integer(), nullable=False),
        sa.Column("tx_hash", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["gold_bar_id"], ["gold_bars.id"]),
        sa.ForeignKeyConstraint(["minted_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_mint_records_gold_bar_id", "mint_records", ["gold_bar_id"])

    op.create_table(
        "portfolio_holdings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("igld_balance_grams", sa.Numeric(18, 4), nullable=False),
        sa.Column("pkr_invested", sa.Numeric(18, 2), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )

    op.create_table(
        "portfolio_transactions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tx_type", sa.String(length=32), nullable=False),
        sa.Column("from_user_id", sa.Integer(), nullable=True),
        sa.Column("to_user_id", sa.Integer(), nullable=True),
        sa.Column("grams", sa.Numeric(18, 4), nullable=False),
        sa.Column("pkr_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("rate_pkr_per_gram", sa.Numeric(18, 2), nullable=False),
        sa.Column("tx_hash", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["from_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["to_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_portfolio_transactions_tx_type", "portfolio_transactions", ["tx_type"])

    op.create_table(
        "redemption_requests",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("voucher_number", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("grams_redeemed", sa.Numeric(18, 4), nullable=False),
        sa.Column("rate_pkr_per_gram", sa.Numeric(18, 2), nullable=False),
        sa.Column("gross_pkr", sa.Numeric(18, 2), nullable=False),
        sa.Column("fee_pkr", sa.Numeric(18, 2), nullable=False),
        sa.Column("net_pkr_payout", sa.Numeric(18, 2), nullable=False),
        sa.Column("bank_code", sa.String(length=32), nullable=False),
        sa.Column("iban", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("burn_tx_hash", sa.String(length=128), nullable=True),
        sa.Column("clearing_reference", sa.String(length=128), nullable=True),
        sa.Column("cleared_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cleared_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["cleared_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("voucher_number"),
    )
    op.create_index("ix_redemption_requests_voucher_number", "redemption_requests", ["voucher_number"])
    op.create_index("ix_redemption_requests_user_id", "redemption_requests", ["user_id"])
    op.create_index("ix_redemption_requests_status", "redemption_requests", ["status"])

    op.create_table(
        "succession_cases",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("deceased_user_id", sa.Integer(), nullable=False),
        sa.Column("initiated_by", sa.Integer(), nullable=False),
        sa.Column("death_cert_path", sa.String(length=512), nullable=True),
        sa.Column("death_cert_hash", sa.String(length=128), nullable=False),
        sa.Column("frc_doc_path", sa.String(length=512), nullable=True),
        sa.Column("frc_doc_hash", sa.String(length=128), nullable=False),
        sa.Column("total_estate_grams", sa.Numeric(18, 4), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("freeze_tx_hash", sa.String(length=128), nullable=True),
        sa.Column("execution_tx_hash", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["deceased_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["initiated_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_succession_cases_deceased_user_id", "succession_cases", ["deceased_user_id"])
    op.create_index("ix_succession_cases_status", "succession_cases", ["status"])

    op.create_table(
        "succession_heirs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        sa.Column("heir_name", sa.String(length=255), nullable=False),
        sa.Column("relationship_type", sa.String(length=64), nullable=False),
        sa.Column("heir_wallet", sa.String(length=64), nullable=False),
        sa.Column("share_bps", sa.Integer(), nullable=False),
        sa.Column("allocated_grams", sa.Numeric(18, 4), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["succession_cases.id"]),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("succession_heirs")
    op.drop_table("succession_cases")
    op.drop_table("redemption_requests")
    op.drop_table("portfolio_transactions")
    op.drop_table("portfolio_holdings")
    op.drop_table("mint_records")
    op.drop_table("gold_bars")
    op.drop_table("workflow_tasks")
    op.drop_table("system_logs")
    op.drop_table("gold_price_rates")
    op.drop_table("banks")
    op.drop_table("purities")
    op.drop_table("refiners")
    op.drop_table("vaults")
    op.drop_table("users")
    op.drop_table("roles")
