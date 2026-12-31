import fastgate
from fastapi import BackgroundTasks
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.exceptions import EmailNotVerifiedError
from app.models.user import User
from app.repositories.user import UserRepository
from app.welcome import send_welcome_email


class UserService:
    """The rules for the users. The service commits, and the repository does not."""

    def __init__(self, session: Session, user_repository: UserRepository, background_tasks: BackgroundTasks) -> None:
        self.session = session
        self.user_repository = user_repository
        # FastAPI runs these tasks after the answer of the request goes out.
        self.background_tasks = background_tasks

    def get_or_create(self, signed_in: fastgate.User) -> User:
        """Give the row of the signed-in person. Make the row at the first sign-in.

        The email and the name of the row follow the values of the provider.

        A person gets one welcome email, when this makes their row.

        Raises:
            EmailNotVerifiedError: If the provider gave no email, or did not say that the email is verified.
        """
        if signed_in.email is None or signed_in.email_verified is not True:
            raise EmailNotVerifiedError()
        user = self.user_repository.get_by_issuer_and_subject(signed_in.issuer, signed_in.id)
        if user is None:
            return self._create(signed_in.issuer, signed_in.id, signed_in.email, signed_in.name)
        if (user.email, user.name) != (signed_in.email, signed_in.name):
            user.email = signed_in.email
            user.name = signed_in.name
            self.user_repository.save(user)
            self.session.commit()
        return user

    def _create(self, issuer: str, subject: str, email: str, name: str | None) -> User:
        """Make the row, and send the welcome email. If a parallel request made the row first, give that row."""
        try:
            user = self.user_repository.save(User(issuer=issuer, subject=subject, email=email, name=name))
            self.session.commit()
        except IntegrityError:
            # The database permits one row for each person, so the other request won. Its row is the user.
            self.session.rollback()
            existing = self.user_repository.get_by_issuer_and_subject(issuer, subject)
            if existing is None:
                # The cause was not a second row for this person.
                raise
            # The other request sends the welcome email.
            return existing
        # The email goes out after the answer, so the request does not wait for the mail server.
        # The task gets values and not the row, so it does not use the session of the request.
        self.background_tasks.add_task(send_welcome_email, user.id, email, name)
        return user
