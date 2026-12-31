import fastgate
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.exceptions import EmailNotVerifiedError
from app.models.user import User
from app.repositories.user import UserRepository


class UserService:
    """The rules for the users. The service commits, and the repository does not."""

    def __init__(self, session: Session, user_repository: UserRepository) -> None:
        self.session = session
        self.user_repository = user_repository

    def get_or_create(self, signed_in: fastgate.User) -> User:
        """Give the row of the signed-in person. Make the row at the first sign-in.

        The email and the name of the row follow the values of the provider.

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
        """Make the row. If a parallel request made it first, give that row."""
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
            return existing
        return user
