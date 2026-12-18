"""Temporal activities wrapping the memo cache (off the event loop via to_thread)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from temporalio import activity

from . import cache


@dataclass
class CacheGetInput:
    key: str


@activity.defn
async def cache_get(inp: CacheGetInput) -> str | None:
    return await asyncio.to_thread(cache.get, inp.key)


@dataclass
class CachePutInput:
    key: str
    payload_json: str


@activity.defn
async def cache_put(inp: CachePutInput) -> None:
    await asyncio.to_thread(cache.put, inp.key, inp.payload_json)
