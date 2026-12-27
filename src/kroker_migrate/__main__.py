"""``python -m kroker_migrate``: the migration job's entry point."""

from kroker_migrate.runner import main

if __name__ == "__main__":
    raise SystemExit(main())
