"""SQLAlchemy database session and engine setup (SQLAlchemy 2.0)."""

from __future__ import annotations

from typing import Union

# Python 3.14 represents ``Optional[X]`` as ``X | None`` (a real
# ``types.UnionType``). SQLAlchemy 2.0.36's ``make_union_type`` forwards the
# decomposed args as a single tuple to ``Union.__getitem__`` without
# unpacking, which raises ``TypeError: ... requires a 'typing.Union' object
# but received a 'tuple'``. Unpack the args so unions scan correctly.
import sqlalchemy.util.typing as _sa_typing  # noqa: E402

_orig_make_union_type = _sa_typing.make_union_type


def _make_union_type_patched(*types):
    # ``types`` is a tuple of already-de-stringified annotation args (e.g.
    # ``(int, NoneType)``). ``typing.Union[types]`` flattens nested unions and
    # produces ``Optional[X]`` correctly on Python 3.14 where ``Optional[X]``
    # is the real ``X | None`` union type.
    return Union[types]


_sa_typing.make_union_type = _make_union_type_patched
del _orig_make_union_type

from typing import Optional

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from app.core.config import BACKEND_DIR, settings
from app.models.base import Base

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if settings.database_url.startswith("sqlite") else {},
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all tables defined on the Base metadata."""
    # Import all models so they are registered on Base.metadata.
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def verify_schema_up_to_date(target_engine: Optional[Engine] = None) -> None:
    """Fail fast at startup if the DB schema or Alembic revision is out of date."""
    from app import models  # noqa: F401

    eng = target_engine or engine
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    script = ScriptDirectory.from_config(alembic_cfg)
    expected_head = script.get_current_head()

    with eng.connect() as conn:
        ctx = MigrationContext.configure(conn)
        current_heads = ctx.get_current_heads()

        if expected_head and current_heads != (expected_head,):
            current_str = ", ".join(current_heads) if current_heads else "<none>"
            raise RuntimeError(
                f"Database schema is out of date (current Alembic revision: {current_str}, "
                f"expected head: {expected_head}). "
                f"Run 'py -m alembic upgrade head' inside '{BACKEND_DIR}' "
                "(or for a pre-Alembic dev DB, run 'py -m alembic stamp 0001_initial_schema; "
                "py -m alembic upgrade head')."
            )

        inspector = inspect(conn)
        existing_tables = set(inspector.get_table_names())
        missing_details = []
        for table_name, table in Base.metadata.tables.items():
            if table_name not in existing_tables:
                missing_details.append(f"missing table '{table_name}'")
                continue
            existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
            for col in table.columns:
                if col.name not in existing_cols:
                    missing_details.append(f"missing column '{table_name}.{col.name}'")

        if missing_details:
            raise RuntimeError(
                "Database schema mismatch detected (" + ", ".join(missing_details) + "). "
                f"Run 'py -m alembic upgrade head' inside '{BACKEND_DIR}'."
            )
