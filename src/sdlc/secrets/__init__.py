"""The secrets of an install (027 T213, FR-PLT-040): see :mod:`sdlc.secrets.backend`.

Nothing here is imported by the CLI's parser: :mod:`sdlc.secrets.cli` adds the verbs without
loading the store.
"""

from __future__ import annotations

from typing import Any

__all__ = [
    "MAX_VALUE_BYTES",
    "Keyring",
    "PostgresSecretsBackend",
    "SecretDecryptError",
    "SecretMeta",
    "SecretNameError",
    "SecretNotFound",
    "SecretValueError",
    "SecretsBackend",
    "SecretsError",
    "SecretsKeyError",
    "check_name",
    "open_envelope",
    "seal",
]


def __getattr__(name: str) -> Any:
    if name in __all__:
        from . import backend

        return getattr(backend, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
