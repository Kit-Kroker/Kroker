"""No query without a scope (027 T405; FR-X-006, FR-PLT-016).

A model's manager answers only through :meth:`ScopedManager.scoped` and
:meth:`ScopedManager.create_in`; every other call raises :class:`UnscopedQuery`, the base manager's
included, and so do ``instance.save()`` and ``instance.delete()``. Writes are ``create_in``, and
``create``, ``bulk_create``, ``update``, ``bulk_update`` and ``delete`` on a scoped queryset.
``raw`` and ``extra`` are refused: their SQL does not carry the scope.

What a scope limits, by the model's class attributes: always the company; ``scope_project`` names
the column held to the scope's projects; ``scope_thread`` holds the row's thread to the threads of
those projects; ``scope_company_rows`` is the project value of the company's own rows, always in.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from django.db import models
from django.db.models import Value
from django.db.models.expressions import DatabaseDefault

# True only while a checked insert runs: Django's save() writes through the base manager.
_inserting: ContextVar[bool] = ContextVar("kroker_scoped_insert", default=False)


class UnscopedQuery(RuntimeError):
    """A query was asked of a model without a scope."""


class OutOfScope(RuntimeError):
    """A write, or a combination of querysets, reaches outside the scope."""


@dataclass(frozen=True)
class Scope:
    """The company, and the projects the caller belongs to."""

    company_id: str
    projects: frozenset[str]
    # 027 T409: every project of the company and the rows that have none (the company Owner)
    company_wide: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.company_id, str) or not self.company_id:
            raise ValueError("a scope names its company")
        if isinstance(self.projects, str):
            raise TypeError("a scope's projects are a collection of ids, not one string")
        object.__setattr__(self, "projects", frozenset(self.projects))
        if type(self.company_wide) is not bool:
            raise TypeError("company_wide is True or False")

    def __reduce__(self) -> tuple[type[Scope], tuple[str, frozenset[str], bool]]:
        return (Scope, (self.company_id, self.projects, self.company_wide))  # validates again


@contextmanager
def _insert() -> Iterator[None]:
    token = _inserting.set(True)
    try:
        yield
    finally:
        _inserting.reset(token)


class ScopedQuerySet(models.QuerySet):
    """A queryset already limited to its scope, that stays so."""

    _scope: Scope | None = None

    def _clone(self) -> ScopedQuerySet:
        clone = super()._clone()
        clone._scope = self._scope
        return clone

    # --- combining: only querysets of the same scope, or the result would reach further ---------

    def _same_scope(self, others: Iterable[Any]) -> None:
        for other in others:
            if not isinstance(other, ScopedQuerySet) or other._scope != self._scope:
                raise OutOfScope("only querysets of one scope combine")

    def __or__(self, other: Any) -> Any:
        self._same_scope([other])
        return super().__or__(other)

    def __and__(self, other: Any) -> Any:
        self._same_scope([other])
        return super().__and__(other)

    def __xor__(self, other: Any) -> Any:
        self._same_scope([other])
        return super().__xor__(other)

    def union(self, *other_qs: Any, all: bool = False) -> Any:  # noqa: A002 - Django's name
        self._same_scope(other_qs)
        return super().union(*other_qs, all=all)

    def intersection(self, *other_qs: Any) -> Any:
        self._same_scope(other_qs)
        return super().intersection(*other_qs)

    def difference(self, *other_qs: Any) -> Any:
        self._same_scope(other_qs)
        return super().difference(*other_qs)

    def raw(self, *args: Any, **kwargs: Any) -> Any:
        raise UnscopedQuery("raw SQL carries no scope")

    def extra(self, *args: Any, **kwargs: Any) -> Any:
        raise UnscopedQuery("raw SQL can break out of the scope's filter")

    # --- writes ---------------------------------------------------------------------------------

    def _within(self, values: dict[str, Any]) -> None:
        """Refuse `values` (column to value, those given) that would place a row outside."""
        scope, model = self._scope, self.model
        assert scope is not None
        if "company_id" in values and values["company_id"] != scope.company_id:
            raise OutOfScope("another company")
        column = model.scope_project
        if column is not None and column in values and not scope.company_wide:
            allowed = set(scope.projects)
            if model.scope_company_rows is not None:
                allowed.add(model.scope_company_rows)
            value = values[column]
            # no project is a company-wide row, where the column can hold none (audit_entry)
            company_wide = value is None and model._meta.get_field(column).null
            if not company_wide and (not isinstance(value, str) or value not in allowed):
                raise OutOfScope("a project outside the scope")
        if model.scope_thread and "thread" in values:
            thread = values["thread"]
            if not isinstance(thread, str) or not _threads(scope).filter(id=thread).exists():
                raise OutOfScope("a thread outside the scope")

    def _placed(self, obj: models.Model) -> dict[str, Any]:
        """The columns of `obj` that place it."""
        columns = ["company_id", self.model.scope_project]
        if self.model.scope_thread:
            columns.append("thread")
        return {column: getattr(obj, column) for column in columns if column is not None}

    def create(self, **fields: Any) -> Any:
        assert self._scope is not None
        fields.setdefault("company_id", self._scope.company_id)
        obj = self.model(**fields)
        self._within(self._placed(obj))
        with _insert():
            obj.save(force_insert=True, using=self.db)
        return obj

    def bulk_create(self, objs: Iterable[Any], *args: Any, **kwargs: Any) -> Any:
        if args or kwargs.get("update_conflicts"):
            raise OutOfScope("a bulk insert may not rewrite the rows it meets")
        rows = list(objs)
        for obj in rows:
            self._within(self._placed(obj))
        return super().bulk_create(rows, **kwargs)

    def bulk_update(self, objs: Iterable[Any], fields: Any, batch_size: int | None = None) -> int:
        # Django filters this queryset by the keys and updates, so the scope holds; a key outside
        # it would match nothing without a word, so it is refused instead. A column that places a
        # row is refused by update(), which is given expressions here.
        self._mutable()
        rows = list(objs)
        for obj in rows:
            self._within(self._placed(obj))
        keys = {obj.pk for obj in rows}
        if rows and self.filter(pk__in=list(keys)).count() != len(keys):
            raise OutOfScope("a row outside the scope")
        return super().bulk_update(rows, fields, batch_size)

    def _mutable(self) -> None:
        if self.model.append_only:
            raise OutOfScope(f"{self.model.__name__} is append-only")

    def delete(self) -> Any:
        self._mutable()
        return super().delete()

    def _raw_delete(self, using: str) -> int:
        self._mutable()
        return super()._raw_delete(using)

    def update(self, **values: Any) -> int:
        self._mutable()
        self._within(values)
        return super().update(**values)


class ScopedManager(models.Manager):
    """The only manager of a control-store model."""

    def get_queryset(self) -> models.QuerySet:
        if _inserting.get():
            return models.QuerySet(self.model, using=self._db)
        raise UnscopedQuery(f"{self.model.__name__}: ask through scoped() or create_in()")

    def scoped(self, scope: Scope) -> ScopedQuerySet:
        if not isinstance(scope, Scope):
            raise TypeError("scoped() takes a Scope")
        model = self.model
        queryset = ScopedQuerySet(model, using=self._db).filter(company_id=scope.company_id)
        if model.scope_project is not None and not scope.company_wide:
            projects = sorted(scope.projects)
            if model.scope_company_rows is not None:
                projects.append(model.scope_company_rows)
            queryset = queryset.filter(**{f"{model.scope_project}__in": projects})
        if model.scope_thread:
            queryset = queryset.filter(thread__in=_threads(scope).values("id"))
        queryset._scope = scope
        return queryset

    def create_in(self, scope: Scope, /, **fields: Any) -> Any:  # a column may be "scope"
        return self.scoped(scope).create(**fields)


def _threads(scope: Scope) -> ScopedQuerySet:
    from ..apps.chat.models import ChatThread

    return ChatThread.objects.scoped(scope)


class IdentityField(models.BigIntegerField):
    """A ``GENERATED ALWAYS AS IDENTITY`` column: an insert sends ``DEFAULT``, never a number of
    ours, and reads back the one the database gave."""

    def pre_save(self, model_instance: models.Model, add: bool) -> Any:
        value = super().pre_save(model_instance, add)
        if add and value is None:
            return DatabaseDefault(Value(None), output_field=self)
        return value

    @property
    def db_returning(self) -> bool:
        return True


# (person, projects) of the personal access token this request is answered under, else None. Reset
# by token_limit_cleared around every request (http/middleware.py).
_token_limit: ContextVar[tuple[str, frozenset[str]] | None] = ContextVar(
    "token_limit", default=None
)


def limit_to_token(person_id: str, projects: frozenset[str]) -> None:
    """For the rest of this request, `person_id` holds the memberships in `projects` alone: a token
    never exceeds its scope, and no token holds the company-wide row (027 T410)."""
    _token_limit.set((person_id, frozenset(projects) - {""}))


@contextmanager
def token_limit_cleared() -> Iterator[None]:
    """One request's worth of the limit: none before it, none after it."""
    before = _token_limit.set(None)
    try:
        yield
    finally:
        _token_limit.reset(before)


def memberships_of(company_id: str, person_id: str) -> list[tuple[str, str]]:
    """``(project, role)`` of every membership of a person: the one read that cannot take the
    caller's projects, because it is what says which projects those are (T408)."""
    from ..apps.identity.models import Membership

    if not isinstance(company_id, str) or not company_id:
        raise ValueError("a membership read names its company")
    queryset = models.QuerySet(Membership).filter(company_id=company_id, person=person_id)
    limit = _token_limit.get()
    if limit is not None and limit[0] == person_id:
        queryset = queryset.filter(project__in=limit[1])
    return list(queryset.values_list("project", "role"))


class ControlModel(models.Model):
    """The base of every control-store model."""

    scope_project: str | None = None
    scope_thread: bool = False
    scope_company_rows: str | None = None
    append_only: bool = False

    objects = ScopedManager()

    class Meta:
        abstract = True
        base_manager_name = "objects"

    # Django writes an instance past every queryset (delete() by the key alone), so the instance
    # methods are refused here; only a checked insert saves.
    def save(self, *args: Any, **kwargs: Any) -> None:
        if not _inserting.get():
            raise UnscopedQuery("write through a scope: create_in() or scoped().update()")
        super().save(*args, **kwargs)

    async def asave(self, *args: Any, **kwargs: Any) -> None:
        raise UnscopedQuery("write through a scope: create_in() or scoped().update()")

    def delete(self, *args: Any, **kwargs: Any) -> Any:
        raise UnscopedQuery("delete through a scope: scoped().filter(...).delete()")

    async def adelete(self, *args: Any, **kwargs: Any) -> Any:
        raise UnscopedQuery("delete through a scope: scoped().filter(...).delete()")
