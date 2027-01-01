import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.exceptions import (
    TransactionCategoryKindMismatchError,
    TransactionCategoryNotOwnError,
    TransactionCounterAmountError,
    TransactionNotFoundError,
    TransferAccountForbiddenError,
    TransferCategoryError,
    TransferCounterAccountNotFoundError,
    TransferCounterAmountNotAllowedError,
    TransferCounterAmountRequiredError,
    TransferSameAccountError,
)
from app.models.account import Account, AccountRole
from app.models.category import Category
from app.models.transaction import (
    Transaction,
    TransactionCategoryPublic,
    TransactionCreate,
    TransactionKind,
    TransactionPage,
    TransactionPublic,
    TransactionQuery,
    TransactionUpdate,
)
from app.models.user import User
from app.repositories.account import AccountRepository
from app.repositories.category import CategoryRepository
from app.repositories.transaction import ListedTransaction, TransactionRepository
from app.rights import AccountAction, role_can, roles_that_can
from app.services.account import AccountService


@dataclass(frozen=True)
class _Accounts:
    """The accounts of one transaction, for the person who asks."""

    # The account in `account_id`. The amount of the transaction is in its currency.
    own: Account
    # The account that receives a transfer. `None` for an expense and for an income.
    counter: Account | None = None
    # A person who is not a member of the counter account does not learn its name.
    sees_counter: bool = False


class TransactionService:
    """The rules for the transactions of an account. The service commits, and the repositories do not.

    A transaction belongs to an account. So each method for one account asks the account service
    first if the person can do the action with the account. The list has the transactions of all the
    accounts of the person. There, the query gives only the accounts where the person can read.

    A transfer belongs to two accounts. A person finds it through each of them. To read it, the right
    in one account is sufficient. To record, change or remove it, the person needs the right in the two.
    """

    def __init__(
        self,
        session: Session,
        transaction_repository: TransactionRepository,
        category_repository: CategoryRepository,
        account_repository: AccountRepository,
        account_service: AccountService,
    ) -> None:
        self.session = session
        self.transaction_repository = transaction_repository
        # The service only reads the categories: to check the category of a transaction, and to show it.
        self.category_repository = category_repository
        # The service only reads the accounts: to find and to check the second account of a transfer.
        self.account_repository = account_repository
        # The account service knows who can read and who can write the data of an account.
        self.account_service = account_service

    def create(self, user: User, account_id: uuid.UUID, transaction_create: TransactionCreate) -> TransactionPublic:
        """Record an expense, an income or a transfer in an account. The person becomes the one who recorded it.

        The money of a transfer leaves the account, and the counter account receives it. A transfer
        is one row. The person needs the right to write in the two accounts.

        Raises:
            AccountNotFoundError: If the account does not exist, or if the person is not a member of it.
            AccountActionForbiddenError: If the role of the person does not permit a write.
            TransactionCategoryNotOwnError: If the person has no category with the ID of the category.
            TransactionCategoryKindMismatchError: If the kind of the category is not the kind of the transaction.
            TransferSameAccountError: If the counter account of a transfer is the account.
            TransferCounterAccountNotFoundError: If the counter account does not exist, or if the person
                is not a member of it.
            TransferAccountForbiddenError: If the role of the person in the counter account does not permit a write.
            TransferCounterAmountRequiredError: If the two accounts have different currencies, and the
                transfer has no counter amount.
            TransferCounterAmountNotAllowedError: If the two accounts have the same currency, and the
                transfer has a counter amount.
        """
        account, _ = self.account_service.get_for_action(user, account_id, AccountAction.WRITE)
        # The rollback below removes the values of the row from the memory, so read the ID first.
        user_id = user.id
        kind = TransactionKind(transaction_create.kind)
        # The values of a new transaction have a counter account for a transfer, and only for a transfer.
        counter_account_id = transaction_create.counter_account_id
        counter = None
        if counter_account_id is not None:
            counter = self._get_counter_account_for_a_new_transfer(
                user_id, account, counter_account_id, transaction_create.counter_amount
            )
        category_id = transaction_create.category_id
        if category_id is not None:
            self._refuse_a_wrong_category(user_id, category_id, kind)
        try:
            transaction = self.transaction_repository.save(
                Transaction(
                    account_id=account_id,
                    kind=kind,
                    amount=transaction_create.amount,
                    date=transaction_create.date,
                    description=transaction_create.description,
                    category_id=category_id,
                    counter_account_id=counter_account_id,
                    counter_amount=transaction_create.counter_amount,
                    created_by=user_id,
                )
            )
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            self._refuse_a_removed_category(user_id, category_id)
            self._refuse_a_removed_counter_account(user_id, counter_account_id)
            # The cause was not the category and not the counter account.
            raise
        # The person can write in the counter account, so the person can learn its name.
        accounts = _Accounts(own=account, counter=counter, sees_counter=True)
        return self._to_public(transaction, accounts, self._category_of(transaction))

    def list_for_user(self, user: User, query: TransactionQuery) -> TransactionPage:
        """Give one page of the transactions of each account where the person has the right to read.

        The query has the filters and the page. The newest transaction comes first. The page also
        has the number of all the transactions that match the filters.

        A transfer is a transaction of its two accounts. So it is in the list when the person can
        read one of them, and it is there one time only. Each transaction is the same as `get` gives it.

        Raises:
            AccountNotFoundError: If the query has the filter of an account that does not exist, or
                of an account where the person is not a member.
        """
        if query.account_id is not None:
            # Without this check, the filter of a closed account gives an empty list, or the transfers
            # between that account and an account of the person. A wrong ID then looks like an
            # account with no transactions.
            self.account_service.get_for_action(user, query.account_id, AccountAction.READ)
        listed, total = self.transaction_repository.list_for_user(user.id, roles_that_can(AccountAction.READ), query)
        return TransactionPage(items=[self._listed_to_public(each) for each in listed], total=total)

    def get(self, user: User, account_id: uuid.UUID, transaction_id: uuid.UUID) -> TransactionPublic:
        """Give a transaction of an account. Each member of the account can read it.

        A transfer is a transaction of its two accounts. So a member of only one of them reads it
        through that account. The answer is the same through each account.

        Raises:
            AccountNotFoundError: If the account does not exist, or if the person is not a member of it.
            TransactionNotFoundError: If the account has no transaction with this ID.
        """
        transaction, accounts = self._get_for_action(user, account_id, transaction_id, AccountAction.READ)
        return self._to_public(transaction, accounts, self._category_of(transaction))

    def update(
        self, user: User, account_id: uuid.UUID, transaction_id: uuid.UUID, transaction_update: TransactionUpdate
    ) -> TransactionPublic:
        """Change the amount, the date, the description or the category of a transaction.

        A value that the change does not have stays as it is. The kind, the account and the person who
        recorded the transaction never change. The counter account of a transfer never changes too.

        A member with the right to write can change a transaction that a different member recorded. Its
        category then belongs to that member. The person can keep it, remove it, or set one of their own.

        A change of a transfer needs the right to write in its two accounts. A transfer has no
        category. It has a counter amount when its two accounts have different currencies, and only
        then. An expense and an income never have a counter amount.

        Raises:
            AccountNotFoundError: If the account does not exist, or if the person is not a member of it.
            AccountActionForbiddenError: If the role of the person does not permit a write.
            TransactionNotFoundError: If the account has no transaction with this ID.
            TransferAccountForbiddenError: If the person cannot write in the second account of a transfer.
            TransactionCategoryNotOwnError: If the person has no category with the ID of the new category.
            TransactionCategoryKindMismatchError: If the kind of the new category is not the kind of the transaction.
            TransferCategoryError: If the change gives a category to a transfer.
            TransferCounterAmountRequiredError: If the change removes the counter amount of a transfer
                between two currencies.
            TransferCounterAmountNotAllowedError: If the change gives a counter amount to a transfer
                in one currency.
            TransactionCounterAmountError: If the change gives a counter amount to an expense or an income.
        """
        transaction, accounts = self._get_for_action(user, account_id, transaction_id, AccountAction.WRITE)
        # The rollback below removes the values of the row from the memory, so read the ID first.
        user_id = user.id
        # Null removes a value, so it is different from a field that the client did not give.
        values = transaction_update.model_dump(exclude_unset=True)
        self._refuse_a_value_of_a_different_kind(accounts, values)
        new_category_id: uuid.UUID | None = values.get("category_id")
        if new_category_id == transaction.category_id:
            # The transaction keeps its category, so there is no new one to check. The category can
            # belong to a different member, and a client can send the ID that the transaction has.
            new_category_id = None
        if new_category_id is not None:
            # The database gives the kind as plain text.
            self._refuse_a_wrong_category(user_id, new_category_id, TransactionKind(transaction.kind))
        try:
            self.transaction_repository.update(transaction, values)
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            self._refuse_a_removed_category(user_id, new_category_id)
            # The cause was not the category.
            raise
        return self._to_public(transaction, accounts, self._category_of(transaction))

    def delete(self, user: User, account_id: uuid.UUID, transaction_id: uuid.UUID) -> None:
        """Remove a transaction from an account.

        A member with the right to write can remove a transaction that a different member recorded.
        The removal of a transfer needs the right to write in its two accounts.

        Raises:
            AccountNotFoundError: If the account does not exist, or if the person is not a member of it.
            AccountActionForbiddenError: If the role of the person does not permit a write.
            TransactionNotFoundError: If the account has no transaction with this ID.
            TransferAccountForbiddenError: If the person cannot write in the second account of a transfer.
        """
        transaction, _ = self._get_for_action(user, account_id, transaction_id, AccountAction.WRITE)
        self.transaction_repository.delete(transaction)
        self.session.commit()

    def _get_for_action(
        self, user: User, account_id: uuid.UUID, transaction_id: uuid.UUID, action: AccountAction
    ) -> tuple[Transaction, _Accounts]:
        """Give the transaction and its accounts, if the person can do the action with the transaction.

        Each method that reads, changes or removes a transaction starts here. The check of the account
        of the path comes first. So only a member with the right to do the action learns if a
        transaction exists.

        A transfer has two accounts, and the path can have each of them. A read needs the right in the
        account of the path only. Each other action changes the balance of the two accounts, so it
        needs the right in the two.

        Raises:
            AccountNotFoundError: If the account does not exist, or if the person is not a member of it.
            AccountActionForbiddenError: If the role of the person does not permit the action.
            TransactionNotFoundError: If the account has no transaction with this ID. The cause can be
                that the transaction is in a different account.
            TransferAccountForbiddenError: If the action is not a read, and the person cannot do it
                with the second account of a transfer.
        """
        account, _ = self.account_service.get_for_action(user, account_id, action)
        transaction = self.transaction_repository.get_by_id_and_account(transaction_id, account_id)
        if transaction is None:
            raise TransactionNotFoundError()
        if transaction.counter_account_id is None:
            # An expense or an income.
            return transaction, _Accounts(own=account)
        # The account of the path is the one that the money leaves, or the one that receives it.
        leaves_the_path_account = transaction.account_id == account_id
        second_id = transaction.counter_account_id if leaves_the_path_account else transaction.account_id
        found = self.account_repository.get_by_id_with_role(second_id, user.id)
        if found is None:
            # A parallel request deleted the second account after the read of the transfer. The
            # transfer went with it.
            raise TransactionNotFoundError()
        second, role = found
        if action != AccountAction.READ and not self._permits(role, action):
            raise TransferAccountForbiddenError()
        if leaves_the_path_account:
            return transaction, _Accounts(
                own=account, counter=second, sees_counter=self._permits(role, AccountAction.READ)
            )
        return transaction, _Accounts(own=second, counter=account, sees_counter=True)

    @staticmethod
    def _permits(role: AccountRole | None, action: AccountAction) -> bool:
        """Tell if a person with this role in an account can do the action. `None` is the role of no member."""
        return role is not None and role_can(role, action)

    def _get_counter_account_for_a_new_transfer(
        self, user_id: uuid.UUID, account: Account, counter_account_id: uuid.UUID, counter_amount: int | None
    ) -> Account:
        """Give the counter account of a new transfer, if the person can send money from the account to it.

        The check of the counter account comes before the check of the counter amount. So only a
        person who can write in the counter account learns from the answer if the two currencies
        are the same.

        Raises:
            TransferSameAccountError: If the counter account is the account.
            TransferCounterAccountNotFoundError: If the counter account does not exist, or if the person
                is not a member of it. The error is the same for the two causes.
            TransferAccountForbiddenError: If the role of the person in the counter account does not permit a write.
            TransferCounterAmountRequiredError: If the two accounts have different currencies, and
                there is no counter amount.
            TransferCounterAmountNotAllowedError: If the two accounts have the same currency, and
                there is a counter amount.
        """
        if counter_account_id == account.id:
            raise TransferSameAccountError()
        found = self.account_repository.get_by_id_and_user(counter_account_id, user_id)
        if found is None:
            raise TransferCounterAccountNotFoundError()
        counter, role = found
        if not self._permits(role, AccountAction.WRITE):
            raise TransferAccountForbiddenError()
        self._refuse_a_wrong_counter_amount(account, counter, counter_amount)
        return counter

    def _refuse_a_removed_counter_account(self, user_id: uuid.UUID, counter_account_id: uuid.UUID | None) -> None:
        """Tell, after the database refused a write, if the cause was the counter account of the transfer.

        A parallel request can delete the counter account after `_get_counter_account_for_a_new_transfer`
        found it. Then the database refuses the transfer, because it has no row for the account.

        Give the ID of the counter account of the new transaction, or `None` when it has none.

        Raises:
            TransferCounterAccountNotFoundError: If the person no longer has the counter account.
        """
        if counter_account_id is None:
            return
        if self.account_repository.get_by_id_and_user(counter_account_id, user_id) is None:
            raise TransferCounterAccountNotFoundError() from None

    def _refuse_a_value_of_a_different_kind(self, accounts: _Accounts, values: Mapping[str, Any]) -> None:
        """Refuse a change with a value that a transaction of this kind cannot have.

        Give the accounts of the transaction, and the values of the change. Null is not a value: a
        form can send null for each field that the transaction does not have.

        Raises:
            TransferCategoryError: If the change gives a category to a transfer.
            TransferCounterAmountRequiredError: If the change removes the counter amount of a transfer
                between two currencies.
            TransferCounterAmountNotAllowedError: If the change gives a counter amount to a transfer
                in one currency.
            TransactionCounterAmountError: If the change gives a counter amount to an expense or an income.
        """
        if accounts.counter is None:
            # An expense or an income.
            if values.get("counter_amount") is not None:
                raise TransactionCounterAmountError()
            return
        if values.get("category_id") is not None:
            raise TransferCategoryError()
        if "counter_amount" in values:
            self._refuse_a_wrong_counter_amount(accounts.own, accounts.counter, values["counter_amount"])

    @staticmethod
    def _refuse_a_wrong_counter_amount(own: Account, counter: Account, counter_amount: int | None) -> None:
        """Refuse a counter amount that a transfer between these two accounts cannot have.

        The counter amount is the amount that the counter account receives, in its own currency. With
        one currency it is the amount that leaves, so the transfer has no second amount. With two
        currencies the app cannot calculate it, so the person gives it.

        Raises:
            TransferCounterAmountNotAllowedError: If the accounts have one currency, and there is a counter amount.
            TransferCounterAmountRequiredError: If the accounts have two currencies, and there is no counter amount.
        """
        same_currency = own.currency == counter.currency
        if same_currency and counter_amount is not None:
            raise TransferCounterAmountNotAllowedError()
        if not same_currency and counter_amount is None:
            raise TransferCounterAmountRequiredError()

    def _refuse_a_wrong_category(self, user_id: uuid.UUID, category_id: uuid.UUID, kind: TransactionKind) -> None:
        """Refuse a category that a transaction of this kind, from this person, cannot get.

        A person gives a transaction only a category of their own.

        Raises:
            TransactionCategoryNotOwnError: If the category does not exist, or if it is the category of a
                different person. The error is the same for the two causes.
            TransactionCategoryKindMismatchError: If the category has a different kind than the transaction.
        """
        category = self.category_repository.get_by_id_and_user(category_id, user_id)
        if category is None:
            raise TransactionCategoryNotOwnError()
        # The two kinds are different enums, so compare their text.
        if category.kind != kind.value:
            raise TransactionCategoryKindMismatchError()

    def _refuse_a_removed_category(self, user_id: uuid.UUID, category_id: uuid.UUID | None) -> None:
        """Tell, after the database refused a write, if the cause was the category of the transaction.

        A parallel request can delete the category after `_refuse_a_wrong_category` found it. Then the
        database refuses the transaction, because it has no row for the category.

        Give the ID of the category that the write gave to the transaction, or `None` when it gave none.

        Raises:
            TransactionCategoryNotOwnError: If the person no longer has the category.
        """
        if category_id is not None and self.category_repository.get_by_id_and_user(category_id, user_id) is None:
            raise TransactionCategoryNotOwnError() from None

    @staticmethod
    def _to_public(
        transaction: Transaction, accounts: _Accounts, category: TransactionCategoryPublic | None
    ) -> TransactionPublic:
        """Give the transaction as a client sees it, with the currency of its account and with its category.

        A transfer also has the name of its counter account, if the person is a member of that account.
        """
        counter = accounts.counter
        return TransactionPublic(
            id=transaction.id,
            account_id=transaction.account_id,
            # The database gives the kind as plain text.
            kind=TransactionKind(transaction.kind),
            amount=transaction.amount,
            currency=accounts.own.currency,
            date=transaction.date,
            description=transaction.description,
            category=category,
            counter_account_id=transaction.counter_account_id,
            counter_account_name=counter.name if counter is not None and accounts.sees_counter else None,
            counter_amount=transaction.counter_amount,
            created_by=transaction.created_by,
            created_at=transaction.created_at,
        )

    def _listed_to_public(self, listed: ListedTransaction) -> TransactionPublic:
        """Give a transaction of a list as a client sees it. The row has all its values, so this reads nothing."""
        accounts = _Accounts(
            own=listed.account,
            counter=listed.counter_account,
            sees_counter=self._permits(listed.counter_role, AccountAction.READ),
        )
        category = None
        if listed.category is not None:
            category = self._category_to_public(listed.category, listed.parent_name)
        return self._to_public(listed.transaction, accounts, category)

    def _category_of(self, transaction: Transaction) -> TransactionCategoryPublic | None:
        """Read the category of a transaction, and give it as each member of its account sees it.

        The answer is `None` for a transaction with no category.

        The search has no owner. A member sees the category of a transaction, also when the category
        belongs to a different member.
        """
        if transaction.category_id is None:
            return None
        found = self.category_repository.get_with_parent_name(transaction.category_id)
        if found is None:
            # A parallel request deleted the category after the read of the transaction.
            return None
        category, parent_name = found
        return self._category_to_public(category, parent_name)

    @staticmethod
    def _category_to_public(category: Category, parent_name: str | None) -> TransactionCategoryPublic:
        """Give the category of a transaction as each member of its account sees it.

        The name of the parent is `None` for a top category.
        """
        return TransactionCategoryPublic(id=category.id, name=category.name, parent_name=parent_name)
