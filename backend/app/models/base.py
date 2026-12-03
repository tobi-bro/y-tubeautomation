"""SQLAlchemy declarative base and shared column mixins."""

from __future__ import annotations

from typing import Union

# Python 3.14 represents ``Optional[X]`` as ``X | None`` (a real
# ``types.UnionType``). SQLAlchemy 2.0.36's ``make_union_type`` forwards the
# decomposed union args as a single tuple to ``Union.__getitem__`` without
# unpacking, which raises ``TypeError: ... requires a 'typing.Union' object
# but received a 'tuple'`` when model classes are scanned. Patch it here so
# the fix is active whenever any model subclassing ``Base`` is imported.
import sqlalchemy.util.typing as _sa_typing  # noqa: E402


def _make_union_type_patched(*types):
    # ``types`` is a tuple of already-de-stringified annotation args (e.g.
    # ``(int, NoneType)``). ``typing.Union[types]`` flattens nested unions and
    # produces ``Optional[X]`` correctly on Python 3.14.
    return Union[types]


_sa_typing.make_union_type = _make_union_type_patched

from datetime import datetime

from sqlalchemy import DateTime
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )
