import fastgate
from fastapi import BackgroundTasks
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.default_categories import default_categories
from app.exceptions import EmailInUseError, EmailNotVerifiedError
from app.models.user import User
from app.repositories.category import CategoryRepository
from app.repositories.user import UserRepository
from app.welcome import send_welcome_email


class UserService:
    """The rules for the users. The service commits, and the repository does not."""

    def __init__(
        self,
        session: Session,
        user_repository: UserRepository,
        category_repository: CategoryRepository,
        background_tasks: BackgroundTasks,
    ) -> None:
        self.session = session
        self.user_repository = user_repository
        self.category_repository = category_repository
        # FastAPI runs these tasks after the answer of the request goes out.
        self.background_tasks = background_tasks

    def get_or_create(self, signed_in: fastgate.User) -> User:
        """Give the row of the signed-in person. Make the row at the first sign-in.

        The email and the name of the row follow the values of the provider.

        A person gets the default set of categories and one welcome email, when this makes their row.

        Raises:
            EmailNotVerifiedError: If the provider gave no email, or did not say that the email is verified.
            EmailInUseError: If a different user has the email. Then no row is made, and no row changes.
        """
        if signed_in.email is None or signed_in.email_verified is not True:
            raise EmailNotVerifiedError()
        user = self.user_repository.get_by_issuer_and_subject(signed_in.issuer, signed_in.id)
        if user is None:
            return self._create(signed_in.issuer, signed_in.id, signed_in.email, signed_in.name)
        if (user.email, user.name) != (signed_in.email, signed_in.name):
            self._follow_provider(user, signed_in.email, signed_in.name)
        return user

    def _follow_provider(self, user: User, email: str, name: str | None) -> None:
        """Put the email and the name of the provider in the row of a known user.

        Raises:
            EmailInUseError: If a different user has the email.
        """
        # The rollback below removes the values of the row from the memory, so read the ID first.
        user_id = user.id
        try:
            user.email = email
            user.name = name
            self.user_repository.save(user)
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            holder = self.user_repository.get_by_email(email)
            if holder is None or holder.id == user_id:
                # The cause was not the email of a different user.
                raise
            raise EmailInUseError() from None

    def _create(self, issuer: str, subject: str, email: str, name: str | None) -> User:
        """Make the row, give the default set of categories, and send the welcome email.

        If a parallel request made the row first, give that row.

        Raises:
            EmailInUseError: If a different user has the email.
        """
        try:
            user = self.user_repository.save(User(issuer=issuer, subject=subject, email=email, name=name))
            # The same transaction as the row of the user. So no person has a row and no categories.
            self.category_repository.save_all(default_categories(user.id))
            self.session.commit()
        except IntegrityError:
            # The database permits one row for each person, so the other request won. Its row is the user.
            self.session.rollback()
            existing = self.user_repository.get_by_issuer_and_subject(issuer, subject)
            if existing is None:
                # The cause was not a second row for this person. The database also permits one row for each email.
                if self.user_repository.get_by_email(email) is not None:
                    raise EmailInUseError() from None
                raise
            # The other request gives the categories and sends the welcome email.
            return existing
        # The email goes out after the answer, so the request does not wait for the mail server.
        # The task gets values and not the row, so it does not use the session of the request.
        self.background_tasks.add_task(send_welcome_email, user.id, email, name)
        return user
