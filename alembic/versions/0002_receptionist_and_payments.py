"""AI receptionist conversations and M-Pesa deposits

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-29
"""

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mpesa_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("checkout_request_id", sa.String(length=64), nullable=True),
        sa.Column("result_code", sa.Integer(), nullable=True),
        sa.Column("amount_kes", sa.String(length=32), nullable=True),
        sa.Column("receipt", sa.String(length=32), nullable=True),
        sa.Column("outcome", sa.String(length=16), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mpesa_events")),
    )
    op.create_index(
        op.f("ix_mpesa_events_checkout_request_id"),
        "mpesa_events",
        ["checkout_request_id"],
        unique=False,
    )
    op.create_table(
        "conversations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("messages", sa.JSON(), nullable=False),
        sa.Column("pending", sa.JSON(), nullable=True),
        sa.Column("turn", sa.Integer(), nullable=False),
        sa.Column("busy_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("handoff_reason", sa.String(length=32), nullable=True),
        sa.Column("handoff_summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["patient_id"], ["patients.id"], name=op.f("fk_conversations_patient_id_patients")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversations")),
    )
    op.create_index(
        op.f("ix_conversations_patient_id"), "conversations", ["patient_id"], unique=False
    )
    op.create_table(
        "chat_turns",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("tools", sa.JSON(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("error", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_chat_turns_conversation_id_conversations"),
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"], ["patients.id"], name=op.f("fk_chat_turns_patient_id_patients")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_turns")),
    )
    op.create_index(op.f("ix_chat_turns_created_at"), "chat_turns", ["created_at"], unique=False)
    op.create_index(
        "ix_chat_turns_patient_created", "chat_turns", ["patient_id", "created_at"], unique=False
    )
    op.create_table(
        "payments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=False),
        sa.Column("amount_kes", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("checkout_request_id", sa.String(length=64), nullable=True),
        sa.Column("receipt", sa.String(length=32), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'paid', 'failed', 'review')",
            name=op.f("ck_payments_status_valid"),
        ),
        sa.CheckConstraint("amount_kes > 0", name=op.f("ck_payments_amount_positive")),
        sa.ForeignKeyConstraint(
            ["appointment_id"],
            ["appointments.id"],
            name=op.f("fk_payments_appointment_id_appointments"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments")),
        sa.UniqueConstraint("checkout_request_id", name=op.f("uq_payments_checkout_request_id")),
        sa.UniqueConstraint("receipt", name=op.f("uq_payments_receipt")),
    )
    op.create_index(
        "uq_payments_active_appointment",
        "payments",
        ["appointment_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'paid')"),
        sqlite_where=sa.text("status IN ('pending', 'paid')"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_payments_active_appointment",
        table_name="payments",
        postgresql_where=sa.text("status IN ('pending', 'paid')"),
        sqlite_where=sa.text("status IN ('pending', 'paid')"),
    )
    op.drop_table("payments")
    op.drop_index("ix_chat_turns_patient_created", table_name="chat_turns")
    op.drop_index(op.f("ix_chat_turns_created_at"), table_name="chat_turns")
    op.drop_table("chat_turns")
    op.drop_index(op.f("ix_conversations_patient_id"), table_name="conversations")
    op.drop_table("conversations")
    op.drop_index(op.f("ix_mpesa_events_checkout_request_id"), table_name="mpesa_events")
    op.drop_table("mpesa_events")
