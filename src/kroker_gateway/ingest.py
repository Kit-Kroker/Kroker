"""The gateway's reads through ingest, from a sync view (027 T411, T420)."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from sdlc.ingest.client import IngestClient


def read(method: str, *args: Any, **kwargs: Any) -> Any:
    """``IngestClient.<method>`` with the client the environment names."""

    async def call() -> Any:
        async with IngestClient.from_env(attempts=1, timeout_s=5.0) as client:
            return await getattr(client, method)(*args, **kwargs)

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(call())
    with ThreadPoolExecutor(max_workers=1) as apart:  # an async caller already runs a loop
        return apart.submit(asyncio.run, call()).result()
