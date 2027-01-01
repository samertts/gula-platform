from datetime import datetime
from typing import cast

from sqlalchemy import or_, select

from app._compat import UTC, to_utc_datetime
from app.identity.models.account import Account, AccountType
from app.identity.models.identity import IdentityRecord, IdentityType
from app.identity.models.person import Person
from app.identity.repositories.base import IdentityRepositoryBase


class AccountRepository(IdentityRepositoryBase[Account]):
    model_class = Account

    async def find_by_login(self, login: str) -> Account | None:
        stmt = select(self.model_class).where(
            or_(
                self.model_class.email == login,
                self.model_class.username == login,
            ),
            self.model_class.is_active.is_(True),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_email(self, email: str) -> Account | None:
        stmt = select(self.model_class).where(
            self.model_class.email == email,
            self.model_class.is_active.is_(True),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_username(self, username: str) -> Account | None:
        stmt = select(self.model_class).where(
            self.model_class.username == username,
            self.model_class.is_active.is_(True),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_phone(self, phone: str) -> Account | None:
        stmt = select(self.model_class).where(
            self.model_class.phone == phone,
            self.model_class.is_active.is_(True),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_identity_id(self, identity_id: str) -> Account | None:
        stmt = select(self.model_class).where(
            self.model_class.identity_id == identity_id,
            self.model_class.is_active.is_(True),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def resolve_person_id(self, identity_id: str) -> str | None:
        stmt = (
            select(IdentityRecord)
            .join(Person, Person.id == IdentityRecord.person_id)
            .where(
                IdentityRecord.id == identity_id,
                IdentityRecord.is_active.is_(True),
                IdentityRecord.status == "active",
                IdentityRecord.identity_type.notin_(
                    [IdentityType.machine.value, IdentityType.enterprise.value]
                ),
                Person.is_active.is_(True),
                Person.is_deceased.is_(False),
            )
            # Serialize account creation and identity revocation for this person.
            .with_for_update(of=(IdentityRecord, Person))
        )
        result = await self.session.execute(stmt)
        identity = result.scalar_one_or_none()
        if identity is None:
            return None
        if (
            identity.expires_at is not None
            and to_utc_datetime(identity.expires_at) <= datetime.now(UTC)
        ):
            return None
        return cast(str, identity.person_id)

    async def validate_nonhuman_identity(
        self, identity_id: str, account_type: AccountType
    ) -> bool:
        expected_types = {
            AccountType.machine: (IdentityType.machine.value,),
            AccountType.service: (IdentityType.enterprise.value,),
            AccountType.system: (
                IdentityType.machine.value,
                IdentityType.enterprise.value,
            ),
        }
        allowed_types = expected_types.get(account_type)
        if not allowed_types:
            return False

        stmt = (
            select(IdentityRecord)
            .where(
                IdentityRecord.id == identity_id,
                IdentityRecord.identity_type.in_(allowed_types),
                IdentityRecord.status == "active",
                IdentityRecord.is_active.is_(True),
            )
            .with_for_update(of=IdentityRecord)
        )
        result = await self.session.execute(stmt)
        identity = result.scalar_one_or_none()
        if identity is None:
            return False
        return (
            identity.expires_at is None
            or to_utc_datetime(identity.expires_at) > datetime.now(UTC)
        )

    async def find_human_by_person_id(self, person_id: str) -> Account | None:
        stmt = (
            select(self.model_class)
            .where(
                self.model_class.person_id == person_id,
                self.model_class.account_type == AccountType.human.value,
            )
        )
        result = await self.session.execute(stmt)
        # The database unique constraint is the invariant. scalar_one_or_none also
        # surfaces legacy corruption instead of silently selecting an arbitrary account.
        return cast(Account | None, result.scalar_one_or_none())

    async def find_locked_accounts(self) -> list[Account]:
        stmt = (
            select(self.model_class)
            .where(
                self.model_class.is_locked.is_(True),
                self.model_class.is_active.is_(True),
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
