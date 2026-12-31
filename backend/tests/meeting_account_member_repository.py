import threading
from collections.abc import Mapping
from typing import Any

from sqlmodel import Session

from app.models.account import AccountMember
from app.repositories.account_member import AccountMemberRepository


class MeetingAccountMemberRepository(AccountMemberRepository):
    """A repository that waits for a second request before it changes or removes a member.

    Two requests that share one barrier act as two parallel requests do at the worst moment: each one
    reads the members before the other one writes. Then each one writes with what it read.

    With a lock on the rows that a request reads, this cannot occur. The second request waits in its
    read, and the first one waits here until the time of the barrier is over. Then the first one writes
    alone, and the second one reads the new rows.
    """

    def __init__(self, session: Session, meeting: threading.Barrier) -> None:
        super().__init__(session)
        self.meeting = meeting

    def update(self, entity: AccountMember, values: Mapping[str, Any]) -> AccountMember:
        self._wait_for_the_other_request()
        return super().update(entity, values)

    def delete(self, entity: AccountMember) -> None:
        self._wait_for_the_other_request()
        super().delete(entity)

    def _wait_for_the_other_request(self) -> None:
        try:
            self.meeting.wait()
        except threading.BrokenBarrierError:
            # The other request did not come in time, or it came and went on.
            pass
