from __future__ import annotations

import json
from datetime import datetime

import httpx
import pytest

from sdlc.memory import hindsight_client as hc
from sdlc.memory.hindsight_api import BANK_PATH, RETAIN_PATH
from sdlc.memory.hindsight_client import HindsightMemory
from sdlc.memory.models import (
    MemoryKind,
    RetainItem,
)
from tests.fakes.hindsight_contract import ContractTransport

_BANK_RESPONSE = {
    "bank_id": "b",
    "name": "b",
    "mission": "",
    "disposition": {"skepticism": 3, "literalism": 3, "empathy": 3},
}


@pytest.fixture(autouse=True)
def _clean():
    hc._clear_bank_cache()
    hc._clear_client_cache()
    yield
    hc._clear_bank_cache()
    hc._clear_client_cache()


def _transport():
    return ContractTransport(
        responses={
            ("PUT", BANK_PATH): _BANK_RESPONSE,
            # The retain 200 response requires success/bank_id/items_count/async.
            ("POST", RETAIN_PATH): {
                "success": True,
                "bank_id": "b",
                "items_count": 1,
                "async": True,
            },
        }
    )


def _client(transport) -> HindsightMemory:
    mem = HindsightMemory(base_url="http://h.local")
    mem._client = httpx.AsyncClient(base_url="http://h.local", transport=transport)
    return mem


def _sent(transport) -> dict:
    post = [r for r in transport.requests if r.method == "POST"][0]
    return json.loads(post.content)


def _item(**over) -> RetainItem:
    base = dict(
        kind=MemoryKind.STAGE_SUMMARY,
        bank="project:default",
        text="the clarifier settled the scope",
        metadata={"stage": "clarify", "run_id": "run-1"},
    )
    base.update(over)
    return RetainItem(**base)


@pytest.mark.asyncio
async def test_retain_sends_content_not_text():
    transport = _transport()
    await _client(transport).retain(_item())
    item = _sent(transport)["items"][0]
    assert item["content"] == "the clarifier settled the scope"
    assert "text" not in item


@pytest.mark.asyncio
async def test_promoted_metadata_becomes_tags_alongside_kind():
    transport = _transport()
    await _client(transport).retain(_item())
    tags = _sent(transport)["items"][0]["tags"]
    assert "kind:stage_summary" in tags
    assert "stage:clarify" in tags


@pytest.mark.asyncio
async def test_unbounded_metadata_keys_stay_out_of_tags():
    transport = _transport()
    await _client(transport).retain(_item())
    item = _sent(transport)["items"][0]
    assert not any(t.startswith("run_id:") for t in item["tags"])
    assert item["metadata"]["run_id"] == "run-1"


@pytest.mark.asyncio
async def test_retain_is_async_with_a_deterministic_operation_id():
    t1, t2 = _transport(), _transport()
    await _client(t1).retain(_item())
    await _client(t2).retain(_item())
    body1, body2 = _sent(t1), _sent(t2)
    assert body1["async"] is True
    assert body1["operation_id"] == body2["operation_id"]
    assert body1["items"][0]["document_id"] == body2["items"][0]["document_id"]


@pytest.mark.asyncio
async def test_different_text_gets_a_different_document_id():
    t1, t2 = _transport(), _transport()
    await _client(t1).retain(_item())
    await _client(t2).retain(_item(text="something else entirely"))
    assert _sent(t1)["items"][0]["document_id"] != _sent(t2)["items"][0]["document_id"]


@pytest.mark.asyncio
async def test_retain_stamps_a_worker_clock_timestamp():
    transport = _transport()
    await _client(transport).retain(_item())
    stamp = _sent(transport)["items"][0]["timestamp"]
    parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    assert parsed.tzinfo is not None


@pytest.mark.asyncio
async def test_retain_ensures_the_bank_first():
    transport = _transport()
    await _client(transport).retain(_item())
    assert transport.requests[0].method == "PUT"


@pytest.mark.asyncio
async def test_current_watermark_is_an_iso_timestamp_and_makes_no_request():
    transport = _transport()
    mem = _client(transport)
    wm = await mem.current_watermark("project:default")
    assert datetime.fromisoformat(wm.replace("Z", "+00:00")).tzinfo is not None
    assert transport.requests == []


# ============================================================================
# 030 T008 (RED): the stored clarify answer. data-model.md section 2 is
# authoritative: `repo` joins the promoted tags; `run_id` and `question_id`
# stay metadata only.
# ============================================================================


@pytest.mark.asyncio
async def test_repo_metadata_becomes_a_tag_beside_stage_and_kind():
    transport = _transport()
    item = _item(
        kind=MemoryKind.STAGE_SUMMARY,
        metadata={"stage": "clarify", "repo": "abc123ab12", "run_id": "run-1"},
    )
    await _client(transport).retain(item)
    tags = _sent(transport)["items"][0]["tags"]
    assert "repo:abc123ab12" in tags
    assert "stage:clarify" in tags
    assert "kind:stage_summary" in tags


@pytest.mark.asyncio
async def test_clarification_kind_is_accepted_and_tagged():
    # RED: 'clarification' is not a MemoryKind yet, so RetainItem rejects it.
    transport = _transport()
    await _client(transport).retain(
        _item(kind="clarification", metadata={"stage": "clarify", "repo": "abc123ab12"})
    )
    assert "kind:clarification" in _sent(transport)["items"][0]["tags"]


@pytest.mark.asyncio
async def test_question_id_and_run_id_stay_metadata_not_tags():
    """Guard, green now and later: the two ids are never promoted, so they
    sit in metadata and never become tags."""
    transport = _transport()
    await _client(transport).retain(
        _item(metadata={"stage": "clarify", "question_id": "q-1", "run_id": "run-1"})
    )
    item = _sent(transport)["items"][0]
    assert item["metadata"]["question_id"] == "q-1"
    assert item["metadata"]["run_id"] == "run-1"
    assert not any(t.startswith(("question_id:", "run_id:")) for t in item["tags"])


@pytest.mark.asyncio
async def test_clarify_answer_tags_are_exactly_kind_stage_and_repo():
    transport = _transport()
    await _client(transport).retain(
        _item(
            kind=MemoryKind.STAGE_SUMMARY,
            metadata={
                "stage": "clarify",
                "repo": "abc123ab12",
                "question_id": "q-1",
                "run_id": "run-1",
            },
        )
    )
    tags = _sent(transport)["items"][0]["tags"]
    assert sorted(tags) == sorted(["kind:stage_summary", "stage:clarify", "repo:abc123ab12"])
