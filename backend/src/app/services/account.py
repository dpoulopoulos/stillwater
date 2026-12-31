import uuid

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.exceptions import (
    AccountActionForbiddenError,
    AccountNotFoundError,
    MemberEmailNotFoundError,
    MemberExistsError,
)
from app.models.account import (
    Account,
    AccountCreate,
    AccountMember,
    AccountMemberCreate,
    AccountMemberPublic,
    AccountPublic,
    AccountRole,
    AccountUpdate,
)
from app.models.user import User
from app.repositories.account import AccountRepository
from app.repositories.account_member import AccountMemberRepository
from app.repositories.user import UserRepository
from app.rights import AccountAction, role_can


class AccountService:
    """The rules for the accounts. The service commits, and the repositories do not."""

    def __init__(
        self,
        session: Session,
        account_repository: AccountRepository,
        account_member_repository: AccountMemberRepository,
        user_repository: UserRepository,
    ) -> None:
        self.session = session
        self.account_repository = account_repository
        self.account_member_repository = account_member_repository
        # The service only reads the users, to find the person that an owner shares an account with.
        self.user_repository = user_repository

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

    def list_members(self, user: User, account_id: uuid.UUID) -> list[AccountMemberPublic]:
        """Give each member of an account, in the order of the emails. Each member can read the list.

        Raises:
            AccountNotFoundError: If the account does not exist, or if the person is not a member of it.
        """
        self._get_for_action(user, account_id, AccountAction.READ)
        members = self.account_member_repository.list_by_account(account_id)
        return [self._member_to_public(member, person) for member, person in members]

    def add_member(self, user: User, account_id: uuid.UUID, member_create: AccountMemberCreate) -> AccountMemberPublic:
        """Give the person with the email access to an account, with the role. Only an owner can do this.

        The access starts at once. The person does not accept an invitation.

        The check of the role comes before the search of the email. So only an owner can learn from
        this method if an email has signed in.

        Raises:
            AccountNotFoundError: If the account does not exist, or if the person is not a member of it.
            AccountActionForbiddenError: If the person is a member, but not an owner.
            MemberEmailNotFoundError: If no user has the email.
            MemberExistsError: If the person with the email is already a member of the account.
        """
        self._get_for_action(user, account_id, AccountAction.MANAGE_MEMBERS)
        person = self.user_repository.get_by_email(member_create.email)
        if person is None:
            raise MemberEmailNotFoundError()
        # The rollback below removes the values of the row from the memory, so read the ID first.
        person_id = person.id
        if self.account_member_repository.get_by_account_and_user(account_id, person_id) is not None:
            raise MemberExistsError()
        try:
            member = self.account_member_repository.save(
                AccountMember(account_id=account_id, user_id=person_id, role=member_create.role)
            )
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            if self.account_member_repository.get_by_account_and_user(account_id, person_id) is None:
                # The cause was not a second row for this person.
                raise
            # A parallel request added the person first.
            raise MemberExistsError() from None
        return self._member_to_public(member, person)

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

    @staticmethod
    def _member_to_public(member: AccountMember, person: User) -> AccountMemberPublic:
        """Give the member as a client sees it, with the email and the name of its user."""
        return AccountMemberPublic(user_id=person.id, email=person.email, name=person.name, role=member.role)
