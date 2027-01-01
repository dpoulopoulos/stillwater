"""What each role can do with an account.

This is the only place that knows it. A service asks `role_can`, and never compares roles itself.
"""

from enum import StrEnum

from app.models.account import AccountRole


class AccountAction(StrEnum):
    # Read the account and its data.
    READ = "read"
    # Write the data of the account. The transactions are the first such data.
    WRITE = "write"
    # Change the name or the type of the account.
    CHANGE_ACCOUNT = "change_account"
    DELETE_ACCOUNT = "delete_account"
    # Add a member, remove a member, or change the role of a member.
    MANAGE_MEMBERS = "manage_members"
    # Remove yourself from the account.
    LEAVE_ACCOUNT = "leave_account"


# Each role has all the rights of the role before it, and some more.
_READER_ACTIONS = frozenset({AccountAction.READ, AccountAction.LEAVE_ACCOUNT})
_WRITER_ACTIONS = _READER_ACTIONS | {AccountAction.WRITE}
_OWNER_ACTIONS = _WRITER_ACTIONS | {
    AccountAction.CHANGE_ACCOUNT,
    AccountAction.DELETE_ACCOUNT,
    AccountAction.MANAGE_MEMBERS,
}

_ACTIONS_OF_ROLE: dict[AccountRole, frozenset[AccountAction]] = {
    AccountRole.READER: _READER_ACTIONS,
    AccountRole.WRITER: _WRITER_ACTIONS,
    AccountRole.OWNER: _OWNER_ACTIONS,
}


def role_can(role: AccountRole, action: AccountAction) -> bool:
    """Tell if a member with this role can do the action."""
    return action in _ACTIONS_OF_ROLE[role]


def roles_that_can(action: AccountAction) -> frozenset[AccountRole]:
    """Give each role that can do the action.

    Use it for a query that must find the accounts where a person can do the action. For one
    account with a known role, use `role_can`.
    """
    return frozenset(role for role, actions in _ACTIONS_OF_ROLE.items() if action in actions)
