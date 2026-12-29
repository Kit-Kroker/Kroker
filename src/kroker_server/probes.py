"""The two probes (api/CONVENTIONS.md, "Probes"): the only routes outside the documents.

No credential, ``GET`` alone, and an empty body at any status, so a caller learns nothing.
"""

from __future__ import annotations

from django.http import HttpRequest, HttpResponse


def _probe(request: HttpRequest, *, ready: bool) -> HttpResponse:
    if request.method != "GET":
        return HttpResponse(status=405, headers={"Allow": "GET"})
    return HttpResponse(status=200 if ready else 503)


async def healthz(request: HttpRequest) -> HttpResponse:
    return _probe(request, ready=True)


async def readyz(request: HttpRequest) -> HttpResponse:
    # The service holds no store or engine connection yet; T405 adds their checks.
    return _probe(request, ready=True)
