# generated — do not edit
# source: api/data-plane/openapi.yaml — regenerate with `python -m scripts.contracts.codegen python`

from __future__ import annotations

from typing import Annotated

from kroker_api._base import ContractModel
from pydantic import Base64Str, ConfigDict, Field


class CodecPayload(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    metadata: Annotated[
        dict[str, Base64Str],
        Field(
            description='Temporal Payload metadata map (`map<string, bytes>`, base64-encoded values). Standard `encoding` values: `anNvbi9wbGFpbg==` (`json/plain`) for plaintext payloads and `ZW5jcnlwdGVkL2tyb2tlci12MQ==` (`encrypted/kroker-v1`) for customer-key-encrypted class-B or workflow payloads.'
        ),
    ]
    data: Annotated[
        Base64Str,
        Field(
            description='Base64-encoded payload bytes (`bytes` in Temporal protojson). Plaintext JSON bytes when `metadata.encoding` is `anNvbi9wbGFpbg==` (`json/plain`); customer-key ciphertext bytes when `metadata.encoding` is `ZW5jcnlwdGVkL2tyb2tlci12MQ==` (`encrypted/kroker-v1`).'
        ),
    ]


class CodecPayloadBatch(ContractModel):
    model_config = ConfigDict(
        extra='forbid',
    )
    payloads: Annotated[
        list[CodecPayload],
        Field(
            description='Ordered list of Temporal protojson Payloads to decode or encode.'
        ),
    ]
