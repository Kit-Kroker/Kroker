"""The migration job of Kroker (027 T104): numbered SQL per database, a ledger, one transaction
per version and an advisory lock. psycopg only: no engine, no Django.

    python -m kroker_migrate          applies (``apply`` is the same)
    python -m kroker_migrate pack     rewrites version 1 from docs/data-model

Everything lives in :mod:`kroker_migrate.runner`.
"""
