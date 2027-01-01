import uuid

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.exceptions import (
    AccountActionForbiddenError,
    AccountNotFoundError,
    LastOwnerError,
    MemberEmailNotFoundError,
    MemberExistsError,
    MemberNotFoundError,
)
from app.models.account import (
    Account,
    AccountCreate,
    AccountMember,
    AccountMemberCreate,
    AccountMemberPublic,
    AccountMemberUpdate,
    AccountPublic,
    AccountRole,
    AccountUpdate,
)
from app.models.user import User
from app.repositories.account import AccountRepository
from app.repositories.account_member import AccountMemberRepository
from app.repositories.transaction import TransactionRepository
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
        transaction_repository: TransactionRepository,
    ) -> None:
        self.session = session
        self.account_repository = account_repository
        self.account_member_repository = account_member_repository
        # The service only reads the users, to find the person that an owner shares an account with.
        self.user_repository = user_repository
        # The service only reads the transactions, to calculate the balance of an account.
        self.transaction_repository = transaction_repository

    def create(self, user: User, account_create: AccountCreate) -> AccountPublic:
        """Make an account, and make the person its owner.

        The two rows are in one transaction. If the second one fails, the first one does not stay.
        """
        account = self.account_repository.save(
            Account(
                name=account_create.name,
                type=account_create.type,
                currency=account_create.currency,
                opening_balance=account_create.opening_balance,
            )
        )
        self.account_member_repository.save(
            AccountMember(account_id=account.id, user_id=user.id, role=AccountRole.OWNER)
        )
        self.session.commit()
        # A new account has no transactions, so its balance is its opening balance.
        return self._to_public(account, AccountRole.OWNER, account.opening_balance)

    def list_for_user(self, user: User) -> list[AccountPublic]:
        """Give each account where the person is a member, in the order of the names.

        One query gives the balances of all the accounts.
        """
        accounts = self.account_repository.list_by_user(user.id)
        balances = self._balances_of([account for account, _ in accounts])
        return [self._to_public(account, role, balances[account.id]) for account, role in accounts]

    def get(self, user: User, account_id: uuid.UUID) -> AccountPublic:
        """Give the account with this ID, if the person is a member of it.

        Raises:
            AccountNotFoundError: If the account does not exist, or if the person is not a member of it.
                The error is the same for the two causes, so a stranger does not learn that an account exists.
        """
        account, role = self.get_for_action(user, account_id, AccountAction.READ)
        return self._to_public(account, role, self._balance_of(account))

    def update(self, user: User, account_id: uuid.UUID, account_update: AccountUpdate) -> AccountPublic:
        """Change the name, the type or the opening balance of an account. Only an owner can do this.

        A value that the change does not have stays as it is. The currency never changes: the amounts
        of an account are in its currency, so a change makes them wrong.

        A change of the opening balance changes the balance by the same amount.

        Raises:
            AccountNotFoundError: If the account does not exist, or if the person is not a member of it.
            AccountActionForbiddenError: If the person is a member, but not an owner.
        """
        account, role = self.get_for_action(user, account_id, AccountAction.CHANGE_ACCOUNT)
        # A value of `None` tells that the client gave no value for the field.
        self.account_repository.update(account, account_update.model_dump(exclude_none=True))
        self.session.commit()
        return self._to_public(account, role, self._balance_of(account))

    def delete(self, user: User, account_id: uuid.UUID) -> None:
        """Remove an account. Only an owner can do this. The member rows go with the account.

        Raises:
            AccountNotFoundError: If the account does not exist, or if the person is not a member of it.
            AccountActionForbiddenError: If the person is a member, but not an owner.
        """
        account, _ = self.get_for_action(user, account_id, AccountAction.DELETE_ACCOUNT)
        self.account_repository.delete(account)
        self.session.commit()

    def list_members(self, user: User, account_id: uuid.UUID) -> list[AccountMemberPublic]:
        """Give each member of an account, in the order of the emails. Each member can read the list.

        Raises:
            AccountNotFoundError: If the account does not exist, or if the person is not a member of it.
        """
        self.get_for_action(user, account_id, AccountAction.READ)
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
        self.get_for_action(user, account_id, AccountAction.MANAGE_MEMBERS)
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

    def update_member(
        self, user: User, account_id: uuid.UUID, user_id: uuid.UUID, member_update: AccountMemberUpdate
    ) -> AccountMemberPublic:
        """Change the role of a member of an account. Only an owner can do this.

        An owner can change each member, also a different owner, and also themselves. An account keeps
        one owner or more: the last owner cannot get a lower role.

        Raises:
            AccountNotFoundError: If the account does not exist, or if the person is not a member of it.
            AccountActionForbiddenError: If the person is a member, but not an owner.
            MemberNotFoundError: If the account has no member with this user ID.
            LastOwnerError: If the change takes the last owner from the account.
        """
        members = self._lock_members_for_action(user, account_id, AccountAction.MANAGE_MEMBERS)
        member = self._find_member(members, user_id)
        person = self.user_repository.get_by_id(user_id)
        if member is None or person is None:
            raise MemberNotFoundError()
        if member_update.role != AccountRole.OWNER:
            self._refuse_the_loss_of_the_last_owner(members, member)
        self.account_member_repository.update(member, {"role": member_update.role})
        self.session.commit()
        return self._member_to_public(member, person)

    def remove_member(self, user: User, account_id: uuid.UUID, user_id: uuid.UUID) -> None:
        """Take the access to an account from a member.

        An owner can remove each member, also a different owner. Each member can remove themselves: this
        is how a person leaves an account. An account keeps one owner or more: the last owner cannot go.

        Raises:
            AccountNotFoundError: If the account does not exist, or if the person is not a member of it.
            AccountActionForbiddenError: If the person is not an owner, and removes a different member.
            MemberNotFoundError: If the account has no member with this user ID.
            LastOwnerError: If the removal takes the last owner from the account.
        """
        action = AccountAction.LEAVE_ACCOUNT if user_id == user.id else AccountAction.MANAGE_MEMBERS
        members = self._lock_members_for_action(user, account_id, action)
        member = self._find_member(members, user_id)
        if member is None:
            raise MemberNotFoundError()
        self._refuse_the_loss_of_the_last_owner(members, member)
        self.account_member_repository.delete(member)
        self.session.commit()

    def get_for_action(self, user: User, account_id: uuid.UUID, action: AccountAction) -> tuple[Account, AccountRole]:
        """Give the account and the role of the person, if the person can do the action with the account.

        Each method that reads or changes the account, or adds a member, starts here. A method that
        changes or removes a member starts with `_lock_members_for_action`. So the check of the role
        is in these two places only.

        A different service that reads or writes the data of an account starts here too.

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

    def _lock_members_for_action(self, user: User, account_id: uuid.UUID, action: AccountAction) -> list[AccountMember]:
        """Lock the member rows of the account, and give them, if the person can do the action.

        Each method that changes or removes a member starts here. A parallel request for the same
        account waits at this point, and then gets the rows as this request left them. So the role of
        the person, and the number of the owners, are correct when the method decides.

        The lock stays until the commit, or until the session of the request closes.

        Raises:
            AccountNotFoundError: If the account does not exist, or if the person is not a member of it.
            AccountActionForbiddenError: If the role of the person does not permit the action.
        """
        members = self.account_member_repository.list_by_account_for_update(account_id)
        own = self._find_member(members, user.id)
        if own is None:
            raise AccountNotFoundError()
        # The database gives the role as plain text.
        if not role_can(AccountRole(own.role), action):
            raise AccountActionForbiddenError()
        return members

    @staticmethod
    def _find_member(members: list[AccountMember], user_id: uuid.UUID) -> AccountMember | None:
        """Give the member row of the person, or `None` when the person is not in the rows."""
        return next((member for member in members if member.user_id == user_id), None)

    @staticmethod
    def _refuse_the_loss_of_the_last_owner(members: list[AccountMember], member: AccountMember) -> None:
        """Refuse an action that takes the owner role from the member, if no other member is an owner.

        The rows must have the lock of `_lock_members_for_action`, or a parallel request can change them.

        Raises:
            LastOwnerError: If the member is the only owner of the account.
        """
        owner_ids = [each.id for each in members if each.role == AccountRole.OWNER]
        if owner_ids == [member.id]:
            raise LastOwnerError()

    def _balance_of(self, account: Account) -> int:
        """Give the balance of one account. See `_balances_of`."""
        return self._balances_of([account])[account.id]

    def _balances_of(self, accounts: list[Account]) -> dict[uuid.UUID, int]:
        """Give the balance of each account, with the ID of the account as the key.

        A balance is the opening balance and what the transactions of the account add and take away.
        One query reads the transactions of all the accounts.
        """
        changes = self.transaction_repository.net_change_by_account([account.id for account in accounts])
        return {account.id: account.opening_balance + changes[account.id] for account in accounts}

    @staticmethod
    def _to_public(account: Account, role: AccountRole, balance: int) -> AccountPublic:
        """Give the account as a client sees it, with the role of the person who asks and the balance."""
        return AccountPublic(
            id=account.id,
            name=account.name,
            type=account.type,
            currency=account.currency,
            created_at=account.created_at,
            role=role,
            opening_balance=account.opening_balance,
            balance=balance,
        )

    @staticmethod
    def _member_to_public(member: AccountMember, person: User) -> AccountMemberPublic:
        """Give the member as a client sees it, with the email and the name of its user."""
        return AccountMemberPublic(user_id=person.id, email=person.email, name=person.name, role=member.role)
