"""The connection, and what a failed call says to a caller."""

from __future__ import annotations

import logging
import os

from temporalio.client import Client
from temporalio.service import RPCError, RPCStatusCode

from sdlc.converter import sdlc_data_converter
from sdlc.temporal_tls import tls_from_env

from ..http.problems import ApiProblem

_log = logging.getLogger(__name__)

ORCHESTRATOR_QUEUE = "kroker-orchestrator"
_client: Client | None = None


class EngineUnavailable(ApiProblem):
    """503: the engine could not be asked. The contract registers no code for a server's own
    failure (its codes are open: a client treats this one as a plain 503), and nothing of the
    transport's message is repeated."""

    def __init__(self) -> None:
        Exception.__init__(self, "503 engine_unavailable")
        self.status, self.code = 503, "engine_unavailable"
        self.title, self.instance = "Service Unavailable", None
        self.detail = "The workflow engine could not be reached."


def unavailable(error: Exception) -> EngineUnavailable:
    _log.warning("temporal call failed: %s", type(error).__name__, exc_info=True)
    return EngineUnavailable()


def not_found() -> ApiProblem:
    """One answer for a run that is absent, another's, or of no project."""
    return ApiProblem(404, "not_found", "No such run.")


def run_closed() -> ApiProblem:
    return ApiProblem(409, "run_not_active", "The run is not active.")


def is_missing(error: Exception) -> bool:
    return isinstance(error, RPCError) and error.status == RPCStatusCode.NOT_FOUND


async def connect() -> Client:
    """The one client of this process."""
    global _client
    if _client is None:
        try:
            _client = await Client.connect(
                os.environ.get("TEMPORAL_HOST", "localhost:7233"),
                namespace=os.environ.get("TEMPORAL_NAMESPACE", "default"),
                data_converter=sdlc_data_converter,
                tls=tls_from_env(),
            )
        except Exception as error:
            raise unavailable(error) from None
    return _client
