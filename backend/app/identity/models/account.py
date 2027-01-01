from __future__ import annotations

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    ForeignKeyConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)

from app._compat import StrEnum
from app.identity.base import IdentityBaseEntity


class AccountType(StrEnum):
    human = "human"
    machine = "machine"
    service = "service"
    system = "system"


class AccountStatus(StrEnum):
    pending_verification = "pending_verification"
    active = "active"
    suspended = "suspended"
    locked = "locked"
    disabled = "disabled"
    deactivated = "deactivated"


class Account(IdentityBaseEntity):
    __tablename__ = "niam_accounts"
    __table_args__ = (
        UniqueConstraint("person_id", name="uq_niam_accounts_person_id"),
        ForeignKeyConstraint(
            ["identity_id", "person_id"],
            ["niam_identities.id", "niam_identities.person_id"],
            name="fk_niam_accounts_identity_person",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "(account_type = 'human' AND person_id IS NOT NULL) "
            "OR (account_type <> 'human' AND person_id IS NULL)",
            name="ck_niam_accounts_person_type_consistency",
        ),
    )

    uuid = Column(String(36), unique=True, nullable=False, index=True)
    identity_id = Column(
        String(26),
        ForeignKey("niam_identities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Only human accounts bind to a natural person; NULL is reserved for non-human principals.
    person_id = Column(
        String(26),
        ForeignKey("niam_persons.id", ondelete="RESTRICT"),
        nullable=True,
        index=False,
    )

    account_type = Column(String(20), default="human", nullable=False)
    status = Column(String(30), default="pending_verification", nullable=False, index=True)

    email = Column(String(200), unique=True, nullable=True, index=True)
    phone = Column(String(30), unique=True, nullable=True, index=True)
    username = Column(String(100), unique=True, nullable=True, index=True)

    password_hash = Column(String(255), nullable=True)
    password_changed_at = Column(DateTime(timezone=True), nullable=True)
    password_expires_at = Column(DateTime(timezone=True), nullable=True)

    mfa_enabled = Column(Boolean, default=False, nullable=False)
    mfa_methods = Column(String(200), nullable=True)
    mfa_secret = Column(String(255), nullable=True)

    is_active = Column(Boolean, default=True, nullable=False)
    is_locked = Column(Boolean, default=False, nullable=False)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    lock_reason = Column(String(200), nullable=True)

    failed_login_attempts = Column(Integer, default=0, nullable=False)
    last_failed_login = Column(DateTime(timezone=True), nullable=True)
    last_login = Column(DateTime(timezone=True), nullable=True)
    last_login_ip = Column(String(45), nullable=True)

    email_verified = Column(Boolean, default=False, nullable=False)
    phone_verified = Column(Boolean, default=False, nullable=False)
    identity_verified = Column(Boolean, default=False, nullable=False)

    activated_at = Column(DateTime(timezone=True), nullable=True)
    deactivated_at = Column(DateTime(timezone=True), nullable=True)
    deactivation_reason = Column(String(200), nullable=True)
