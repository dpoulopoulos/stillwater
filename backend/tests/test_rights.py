from itertools import product

import pytest

from app.models.account import AccountRole
from app.rights import AccountAction, role_can

# Each role with each action, and if the role can do the action.
RIGHTS = [
    (AccountRole.READER, AccountAction.READ, True),
    (AccountRole.READER, AccountAction.WRITE, False),
    (AccountRole.READER, AccountAction.CHANGE_ACCOUNT, False),
    (AccountRole.READER, AccountAction.DELETE_ACCOUNT, False),
    (AccountRole.READER, AccountAction.MANAGE_MEMBERS, False),
    (AccountRole.READER, AccountAction.LEAVE_ACCOUNT, True),
    (AccountRole.WRITER, AccountAction.READ, True),
    (AccountRole.WRITER, AccountAction.WRITE, True),
    (AccountRole.WRITER, AccountAction.CHANGE_ACCOUNT, False),
    (AccountRole.WRITER, AccountAction.DELETE_ACCOUNT, False),
    (AccountRole.WRITER, AccountAction.MANAGE_MEMBERS, False),
    (AccountRole.WRITER, AccountAction.LEAVE_ACCOUNT, True),
    (AccountRole.OWNER, AccountAction.READ, True),
    (AccountRole.OWNER, AccountAction.WRITE, True),
    (AccountRole.OWNER, AccountAction.CHANGE_ACCOUNT, True),
    (AccountRole.OWNER, AccountAction.DELETE_ACCOUNT, True),
    (AccountRole.OWNER, AccountAction.MANAGE_MEMBERS, True),
    (AccountRole.OWNER, AccountAction.LEAVE_ACCOUNT, True),
]


@pytest.mark.parametrize(("role", "action", "permitted"), RIGHTS)
def test_a_role_can_do_only_its_actions(role: AccountRole, action: AccountAction, permitted: bool) -> None:
    assert role_can(role, action) is permitted


def test_the_tests_check_each_role_with_each_action() -> None:
    # A new role or a new action needs a new line in the list above.
    checked = [(role, action) for role, action, _ in RIGHTS]

    assert sorted(checked) == sorted(product(AccountRole, AccountAction))
