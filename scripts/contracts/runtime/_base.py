"""The base of every generated model. Copied into ``kroker_api`` by codegen; edit it in
``scripts/contracts/runtime/``."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, model_validator

NON_NULL = "x-kroker-nonnull"


def _unset(value: Any) -> bool:
    return value is None


class ContractModel(BaseModel):
    """An optional property that the contract does not call nullable is absent or a value: an
    explicit ``null`` is refused, and an unset one is not sent.

    The annotation stays ``X | None`` so that code can leave it out and type checkers can see it.
    """

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        super().__pydantic_init_subclass__(**kwargs)
        # a field that may not be null is left out when it holds none; no model serializer, which
        # would make the serialisation schema "anything"
        marked = [cls.model_fields[name] for name in cls._non_null()]
        for field in marked:
            field.exclude_if = _unset
        if marked:
            cls.model_rebuild(force=True, raise_errors=False)

    @classmethod
    def _non_null(cls) -> dict[str, str]:
        """Field name to wire name, of the fields that may not be null."""
        return {
            name: field.alias or name
            for name, field in cls.model_fields.items()
            if isinstance(field.json_schema_extra, dict) and field.json_schema_extra.get(NON_NULL)
        }

    @model_validator(mode="before")
    @classmethod
    def _refuse_null(cls, data: Any) -> Any:
        if isinstance(data, Mapping):
            for name, wire in cls._non_null().items():
                for key in {name, wire}:
                    if key in data and data[key] is None:
                        raise ValueError(f"{wire} may be left out, never null")
        return data

    @model_validator(mode="after")
    def _refuse_null_from_attributes(self) -> ContractModel:
        for name, wire in type(self)._non_null().items():
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{wire} may be left out, never null")
        return self
