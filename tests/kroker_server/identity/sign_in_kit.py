"""027 T407: the kit behind test_sign_in.py. A helper, not a test module: nothing here is collected.

`child()` runs `sign_in_probes.<probe>()` in an interpreter of its own, with Django configured from
the environment the row gives it and nothing else of the caller's (every KROKER_ variable is
dropped first). The test process never configures Django. `oidc_env()` is the environment a flow
needs to reach a stub provider. `control_database` is the docker control store, as in
test_models_match_ddl.py.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent  # tests/kroker_server/identity
KIT = HERE.parent  # tests/kroker_server: control_db and models_kit live here
REPO = HERE.parents[2]
SRC = REPO / "src"
sys.path.insert(0, str(KIT))

from control_db import control_database  # noqa: E402 - the path above is the kit's own

__all__ = ["child", "control_database", "oidc_env", "PUBLIC_URL", "COMPANY"]

PUBLIC_URL = "https://console.example.test"
COMPANY = "company"  # KROKER_COMPANY_ID's default


def oidc_env(stub, *, public: str = PUBLIC_URL, dsn: str | None = None) -> dict[str, str]:
    """The environment of a flow against `stub`: the issuer, client, secret and public URL."""
    environment = {
        "KROKER_OIDC_ISSUER": stub.issuer,
        "KROKER_OIDC_CLIENT_ID": stub.client_id,
        "KROKER_PUBLIC_URL": public,
    }
    if stub.client_secret is not None:
        environment["KROKER_OIDC_CLIENT_SECRET"] = stub.client_secret
    if dsn is not None:
        environment["KROKER_CONTROL_DSN"] = dsn
    return environment


def child(
    probe: str,
    env: dict[str, str] | None = None,
    *,
    settings: str = "kroker_server.settings.dev",
    module: str = "sign_in_probes",
) -> dict:
    """Run <module>.<probe>() in a child interpreter (sign_in_probes unless the module says
    otherwise); return the JSON it printed last.

    A child that exits non-zero or prints nothing returns {"crash": <its stderr tail>}, so the test
    that reads it fails with the reason rather than with a KeyError.
    """
    command = f"import {module} as probes; probes._setup(); probes.{probe}(); probes._emit()"
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("DJANGO_", "KROKER_", "PYTHONPATH"))
    }
    environment["PYTHONPATH"] = os.pathsep.join([str(SRC), str(HERE), str(KIT)])
    environment["DJANGO_SETTINGS_MODULE"] = settings
    environment.update(env or {})
    done = subprocess.run(
        [sys.executable, "-c", command],
        cwd=REPO,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or not lines:
        return {"crash": done.stderr[-1500:] or f"exit {done.returncode}, no output"}
    return json.loads(lines[-1])
