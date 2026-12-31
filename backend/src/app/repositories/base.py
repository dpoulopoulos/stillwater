import uuid
from collections.abc import Iterable, Mapping
from typing import Any

from sqlmodel import Session, SQLModel


class BaseRepository[T: SQLModel]:
    """The operations that each repository has. A repository is the only layer that talks to the session.

    A repository adds to the session and flushes. It never commits and never rolls back: the service
    does that, so the service has the final word on a transaction.
    """

    def __init__(self, session: Session, model_class: type[T]) -> None:
        self.session = session
        self.model_class = model_class

    def _flush(self) -> None:
        """Send the changes of the session to the database. They are not final before the commit."""
        self.session.flush()

    def get_by_id(self, entity_id: uuid.UUID) -> T | None:
        """Give the row with this ID, or `None` when there is none."""
        return self.session.get(self.model_class, entity_id)

    def add(self, entity: T) -> None:
        """Put the entity in the session. The next flush writes it."""
        self.session.add(entity)

    def save(self, entity: T) -> T:
        """Write a new or a changed entity to the database. The service must commit."""
        self.add(entity)
        self._flush()
        return entity

    def save_all(self, entities: Iterable[T]) -> list[T]:
        """Write each new or changed entity to the database, in one flush. The service must commit.

        The rows of one table go to the database in the order of the entities.
        """
        saved = list(entities)
        self.session.add_all(saved)
        self._flush()
        return saved

    def update(self, entity: T, values: Mapping[str, Any]) -> T:
        """Put the values in the entity, and write the change to the database. The service must commit.

        Each key is the name of a field. A field that the values do not have stays as it is.

        Raises:
            ValueError: If a key is not a field of the entity. Then no value changes.
        """
        unknown = sorted(values.keys() - self.model_class.model_fields.keys())
        if unknown:
            fields = ", ".join(f"`{field}`" for field in unknown)
            raise ValueError(f"`{self.model_class.__name__}` has no field {fields}.")
        for field, value in values.items():
            setattr(entity, field, value)
        return self.save(entity)

    def delete(self, entity: T) -> None:
        """Remove the row of the entity from the database. The service must commit."""
        self.session.delete(entity)
        self._flush()
