import uuid

from sqlmodel import Session

from app.exceptions import AccountActionForbiddenError, AccountNotFoundError
from app.models.account import Account, AccountCreate, AccountMember, AccountPublic, AccountRole, AccountUpdate
from app.models.user import User
from app.repositories.account import AccountRepository
from app.repositories.account_member import AccountMemberRepository
from app.rights import AccountAction, role_can


class AccountService:
    """The rules for the accounts. The service commits, and the repositories do not."""

    def __init__(
        self,
        session: Session,
        account_repository: AccountRepository,
        account_member_repository: AccountMemberRepository,
    ) -> None:
        self.session = session
        self.account_repository = account_repository
        self.account_member_repository = account_member_repository

    def create(self, user: User, account_create: AccountCreate) -> AccountPublic:
        """Make an account, and make the person its owner.

        The two rows are in one transaction. If the second one fails, the first one does not stay.
        """
        account = self.account_repository.save(
            Account(name=account_create.name, type=account_create.type, currency=account_create.currency)
        )
        self.account_member_repository.save(
            AccountMember(account_id=account.id, user_id=user.id, role=AccountRole.OWNER)
        )
        self.session.commit()
        return self._to_public(account, AccountRole.OWNER)

    def list_for_user(self, user: User) -> list[AccountPublic]:
        """Give each account where the person is a member, in the order of the names."""
        return [self._to_public(account, role) for account, role in self.account_repository.list_by_user(user.id)]

    def get(self, user: User, account_id: uuid.UUID) -> AccountPublic:
        """Give the account with this ID, if the person is a member of it.

        Raises:
            AccountNotFoundError: If the account does not exist, or if the person is not a member of it.
                The error is the same for the two causes, so a stranger does not learn that an account exists.
        """
        account, role = self._get_for_action(user, account_id, AccountAction.READ)
        return self._to_public(account, role)

    def update(self, user: User, account_id: uuid.UUID, account_update: AccountUpdate) -> AccountPublic:
        """Change the name or the type of an account. Only an owner can do this.

        A value that the change does not have stays as it is. The currency never changes: the amounts
        of an account are in its currency, so a change makes them wrong.

        Raises:
            AccountNotFoundError: If the account does not exist, or if the person is not a member of it.
            AccountActionForbiddenError: If the person is a member, but not an owner.
        """
        account, role = self._get_for_action(user, account_id, AccountAction.CHANGE_ACCOUNT)
        # A value of `None` tells that the client gave no value for the field.
        self.account_repository.update(account, account_update.model_dump(exclude_none=True))
        self.session.commit()
        return self._to_public(account, role)

    def delete(self, user: User, account_id: uuid.UUID) -> None:
        """Remove an account. Only an owner can do this. The member rows go with the account.

        Raises:
            AccountNotFoundError: If the account does not exist, or if the person is not a member of it.
            AccountActionForbiddenError: If the person is a member, but not an owner.
        """
        account, _ = self._get_for_action(user, account_id, AccountAction.DELETE_ACCOUNT)
        self.account_repository.delete(account)
        self.session.commit()

    def _get_for_action(self, user: User, account_id: uuid.UUID, action: AccountAction) -> tuple[Account, AccountRole]:
        """Give the account and the role of the person, if the person can do the action with the account.

        Each method that uses one account starts here, so the check of the role is in one place.

        Raises:
            AccountNotFoundError: If the account does not exist, or if the person is not a member of it.
            AccountActionForbiddenError: If the role of the person does not permit the action.
        """
        found = self.account_repository.get_by_id_and_user(account_id, user.id)
        if found is None:
            raise AccountNotFoundError()
        account, role = found
        if not role_can(role, action):
            raise AccountActionForbiddenError()
        return account, role

    @staticmethod
    def _to_public(account: Account, role: AccountRole) -> AccountPublic:
        """Give the account as a client sees it, with the role of the person who asks."""
        return AccountPublic(
            id=account.id,
            name=account.name,
            type=account.type,
            currency=account.currency,
            created_at=account.created_at,
            role=role,
        )
