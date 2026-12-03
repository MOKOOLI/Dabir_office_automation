from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models import LetterSequence


def next_letter_sequence(db: Session, *, organization_id, letter_year: int, letter_type: str) -> int:
    """Atomically reserve the next number for one organization/year/type scope.

    The caller must commit the surrounding transaction. PostgreSQL and modern
    SQLite both implement this with a single INSERT .. ON CONFLICT .. RETURNING,
    avoiding the unsafe read-then-increment race.
    """
    if letter_type not in {"incoming", "outgoing", "internal"}:
        raise ValueError("نوع مکاتبه معتبر نیست")
    if letter_year < 1300 or letter_year > 1600:
        raise ValueError("سال مکاتبه معتبر نیست")

    dialect = db.get_bind().dialect.name
    values = {"organization_id": organization_id, "letter_year": letter_year, "letter_type": letter_type, "last_value": 1}
    if dialect == "postgresql":
        statement = pg_insert(LetterSequence).values(**values)
        statement = statement.on_conflict_do_update(
            constraint="uq_letter_sequence_scope",
            set_={"last_value": LetterSequence.last_value + 1, "updated_at": func.now()},
        ).returning(LetterSequence.last_value)
    elif dialect == "sqlite":
        statement = sqlite_insert(LetterSequence).values(**values)
        statement = statement.on_conflict_do_update(
            index_elements=[LetterSequence.organization_id, LetterSequence.letter_year, LetterSequence.letter_type],
            set_={"last_value": LetterSequence.last_value + 1, "updated_at": func.now()},
        ).returning(LetterSequence.last_value)
    else:
        raise RuntimeError(f"Database dialect is not supported for atomic numbering: {dialect}")

    return int(db.execute(statement).scalar_one())
