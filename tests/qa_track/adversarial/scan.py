"""Q409: the canary scanner. NFR-P7-05; the secret canary check (gate2-signoff section 3, QA-4).

A scan reads every store a secret could be written into and reports each place the canary text
appears, in three encodings (raw, base64, hex): a leak that encodes is still a leak. The stores:

- both databases of the stack (`pg_dump --data-only` of each, through the compose route the zone
  tests use: `docker compose -p kroker-qa exec -T postgres pg_dump`);
- every bucket of the object store (the bucket listing, then every key it names);
- the Temporal history of every workflow in the run's namespace (`temporal workflow list`, then
  `temporal workflow show` for each id);
- the compose logs of every service;
- every API read the scanning principal may make: each control-plane list operation with no required
  parameter, read with the principal's bearer token and project scope;
- the memory store (Hindsight). Its read API is not pinned in the tree, so it is reported as
  unavailable, never as scanned.

A store that cannot be read is reported in `unavailable` with its reason. The test that uses this
scanner must not pass while a required store is unavailable: it skips, naming the store.

Artifacts this module reads (none is written by a task yet; each store is unavailable without
its input):
- `credentials.json` in the state directory: the admin login, `databases` (a list of database
  names), `buckets` (`{"endpoint": "...", "names": [...]}`), and `temporal` (`{"namespace":
  "..."}`). The shape is Q404's, extended with the keys above.
"""

from __future__ import annotations

import base64
import json
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from html import unescape
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import quote, urlencode

import yaml

from scripts.contracts.bundle import bundle, root_for
from tests.qa_track.stack import api, driver

REPO = Path(__file__).resolve().parents[3]
COMPOSE = REPO / "docker-compose.yml"
COMPOSE_PROJECT = "kroker-qa"
CREDENTIALS = driver.STATE_DIR / "credentials.json"
TIMEOUT_SECONDS = 300
MAX_PAGES = 20
KEY_TAG = re.compile(r"<Key>([^<]+)</Key>")
BUCKET_TAG = re.compile(r"<Bucket>\s*<Name>([^<]+)</Name>")
REQUIRED_STORES = (
    "postgres",
    "buckets",
    "temporal",
    "compose-logs",
    "api-reads",
    "memory",
)


@dataclass(frozen=True)
class Hit:
    store: str
    location: str
    encoding: str


@dataclass
class ScanReport:
    hits: list[Hit] = field(default_factory=list)
    scanned: dict[str, int] = field(default_factory=dict)
    unavailable: dict[str, str] = field(default_factory=dict)

    @property
    def complete(self) -> bool:
        """Whether every required store was read. A scan that is not complete proves nothing.

        A store that yielded nothing read nothing: a 401 from the API, an empty bucket listing, or a
        listing that found no workflows leaves the count at zero, and zero is not a clean scan.
        Every required store must yield at least one blob.
        """
        return not self.unavailable and all(
            self.scanned.get(store, 0) > 0 for store in REQUIRED_STORES
        )


class StoreUnavailable(Exception):
    """A store the scan cannot read, with the reason it cannot."""


class Store(Protocol):
    name: str

    def blobs(self) -> Iterator[tuple[str, str]]:
        """(location, text) for everything the store holds that a secret could have reached."""


BASE64_ALIGNMENTS = range(3)


def encodings_of(text: str) -> dict[str, str]:
    """The canary's text as it could appear, in every encoding a leak could carry it in: raw, hex in
    both cases, and base64 (standard and URL-safe) at each of the three alignments.

    Base64 depends on where the bytes sit in the stream: the canary inside `ab` + canary + `cd` has
    different base64 characters from the canary alone. Temporal stores its payloads base64-encoded
    at whatever offset they land, so an aligned-only needle misses them. For an alignment of `o`
    bytes before the canary, a base64 character is the canary's own only when its six bits lie
    wholly inside the canary: from character ceil(8o/6) up to, not including, floor(8(o+n)/6). The
    needle is exactly those characters, so the bytes beside the canary never enter it.
    """
    raw = text.encode("utf-8")
    needles = {"raw": text, "hex": raw.hex(), "hex-upper": raw.hex().upper()}
    for offset in BASE64_ALIGNMENTS:
        stream = b"\x00" * offset + raw
        first = -(-8 * offset // 6)
        last = 8 * (offset + len(raw)) // 6
        for label, encoder in (
            ("base64", base64.b64encode),
            ("base64url", base64.urlsafe_b64encode),
        ):
            needles[f"{label}@{offset}"] = encoder(stream).decode("ascii")[first:last]
    return needles


def scan(canary: str, stores: list[Store]) -> ScanReport:
    """Reads every store and reports each place the canary appears, in any of its encodings."""
    needles = encodings_of(canary)
    report = ScanReport()
    for store in stores:
        try:
            count = 0
            for location, text in store.blobs():
                count += 1
                for encoding, needle in needles.items():
                    if needle in text:
                        report.hits.append(Hit(store.name, location, encoding))
            report.scanned[store.name] = report.scanned.get(store.name, 0) + count
        except StoreUnavailable as reason:
            report.unavailable[store.name] = str(reason)
    return report


# ---------------------------------------------------------------- compose, shared


def _compose_services() -> set[str]:
    if not COMPOSE.is_file():
        return set()
    document = yaml.safe_load(COMPOSE.read_text(encoding="utf-8")) or {}
    return set((document.get("services") or {}).keys())


def _compose(*args: str, env: Mapping[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", "compose", "-p", COMPOSE_PROJECT, *args],
        cwd=REPO,
        env=dict(env) if env is not None else driver.compose_environment(),
        capture_output=True,
        text=True,
        timeout=TIMEOUT_SECONDS,
        check=False,
    )


def _credentials() -> dict[str, Any]:
    if not CREDENTIALS.is_file():
        raise StoreUnavailable(f"{CREDENTIALS} is absent (T113 / T216 / T720 provide it)")
    return json.loads(CREDENTIALS.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- the stores


@dataclass
class PostgresStore:
    """Every database on the server, every table's data, from pg_dump. The admin login reads all.

    The databases are the union of the ones credentials.json names and the ones the server lists
    (pg_database), so a database the file does not name is still read.
    """

    name: str = "postgres"

    def blobs(self) -> Iterator[tuple[str, str]]:
        if "postgres" not in _compose_services():
            raise StoreUnavailable("docker-compose.yml has no postgres service yet (T113)")
        creds = _credentials()
        try:
            admin = creds["roles"]["admin"]
        except (KeyError, TypeError) as missing:
            raise StoreUnavailable(f"credentials.json names no admin login: {missing!r}") from None
        env = {**driver.compose_environment(), "PGPASSWORD": admin["password"]}
        databases = set(creds.get("databases") or [])
        if isinstance(creds.get("database"), dict) and creds["database"].get("name"):
            databases.add(creds["database"]["name"])
        listed = _compose(
            "exec",
            "-T",
            "-e",
            "PGPASSWORD",
            "postgres",
            "psql",
            "-U",
            admin["user"],
            "-d",
            "postgres",
            "-At",
            "-c",
            "SELECT datname FROM pg_database WHERE NOT datistemplate",
            env=env,
        )
        if listed.returncode != 0:
            raise StoreUnavailable(f"psql listed no databases: {listed.stderr.strip()[-160:]}")
        databases |= set(filter(None, listed.stdout.split()))
        if not databases:
            raise StoreUnavailable("no database is named or listed")
        for database in sorted(databases):
            dump = _compose(
                "exec",
                "-T",
                "-e",
                "PGPASSWORD",
                "postgres",
                "pg_dump",
                "-U",
                admin["user"],
                "-d",
                database,
                "--data-only",
                "--no-owner",
                env=env,
            )
            if dump.returncode != 0:
                raise StoreUnavailable(
                    f"pg_dump of {database} failed: {dump.stderr.strip()[-160:]}"
                )
            yield f"postgres:{database}", dump.stdout


@dataclass
class BucketStore:
    """Every key of every bucket the endpoint holds, through the S3 API (ListBuckets, then
    ListObjects v1 with marker paging). Buckets the file names are read too."""

    name: str = "buckets"

    def blobs(self) -> Iterator[tuple[str, str]]:
        config = _credentials().get("buckets") or {}
        if not config.get("endpoint"):
            raise StoreUnavailable("credentials.json names no bucket endpoint (T216)")
        endpoint = config["endpoint"].rstrip("/")
        names = set(config.get("names") or []) | set(_bucket_names(endpoint))
        if not names:
            raise StoreUnavailable("the endpoint lists no bucket and none is named")
        for bucket in sorted(names):
            yield from _bucket_objects(endpoint, bucket)


def _bucket_names(endpoint: str) -> list[str]:
    return BUCKET_TAG.findall(_http_get(f"{endpoint}/"))


def _bucket_objects(endpoint: str, bucket: str) -> Iterator[tuple[str, str]]:
    """Every object of one bucket. A truncated listing continues from its last key; a listing that
    does not finish within MAX_PAGES is unavailable, never silently cut short."""
    quoted = quote(bucket, safe="")
    marker = ""
    for _ in range(MAX_PAGES):
        query = f"?{urlencode({'marker': marker})}" if marker else ""
        page = _http_get(f"{endpoint}/{quoted}/{query}")
        yield f"bucket:{bucket}/", page
        keys = [unescape(key) for key in KEY_TAG.findall(page)]
        for key in keys:
            yield f"bucket:{bucket}/{key}", _http_get(f"{endpoint}/{quoted}/{quote(key, safe='/')}")
        if "<IsTruncated>true</IsTruncated>" not in page:
            return
        if not keys:
            raise StoreUnavailable(f"bucket {bucket} is truncated and names no key to continue")
        marker = keys[-1]
    raise StoreUnavailable(f"bucket {bucket} lists more than {MAX_PAGES} pages; not all read")


def _http_get(url: str) -> str:
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response:
            return response.read().decode("utf-8", errors="replace")
    except urllib.error.URLError as reason:
        raise StoreUnavailable(f"GET {url} failed: {reason}") from reason


@dataclass
class TemporalStore:
    """The history of every workflow in the namespace. The CLI's flags are the image's own; they
    are pinned when T713 lands, and a flag the image does not take makes the store unavailable."""

    name: str = "temporal"

    def blobs(self) -> Iterator[tuple[str, str]]:
        if "temporal" not in _compose_services():
            raise StoreUnavailable("docker-compose.yml has no temporal service")
        namespace = (_credentials().get("temporal") or {}).get("namespace")
        if not namespace:
            raise StoreUnavailable("credentials.json names no Temporal namespace")
        listing = _compose(
            "exec",
            "-T",
            "temporal",
            "temporal",
            "workflow",
            "list",
            "--namespace",
            namespace,
            "--output",
            "json",
        )
        if listing.returncode != 0:
            raise StoreUnavailable(
                f"temporal workflow list failed: {listing.stderr.strip()[-160:]}"
            )
        for workflow in _json_lines(listing.stdout):
            workflow_id = workflow.get("workflowId") or workflow.get("execution", {}).get(
                "workflowId"
            )
            if not workflow_id:
                continue
            shown = _compose(
                "exec",
                "-T",
                "temporal",
                "temporal",
                "workflow",
                "show",
                "--namespace",
                namespace,
                "--workflow-id",
                workflow_id,
                "--output",
                "json",
            )
            if shown.returncode == 0:
                yield f"temporal:{workflow_id}", shown.stdout


def _json_lines(text: str) -> list[dict[str, Any]]:
    """The CLI prints one JSON object per workflow, or one JSON array; both are read."""
    text = text.strip()
    if not text:
        return []
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    return parsed if isinstance(parsed, list) else [parsed]


@dataclass
class ComposeLogsStore:
    """The logs of every service of the stack, from the compose route the driver uses."""

    name: str = "compose-logs"

    def blobs(self) -> Iterator[tuple[str, str]]:
        logs = _compose("logs", "--no-color")
        if logs.returncode != 0:
            raise StoreUnavailable(f"compose logs failed: {logs.stderr.strip()[-160:]}")
        yield "compose:logs", logs.stdout


@dataclass
class ApiStore:
    """Every API read each persona may make: each control-plane list with no required parameter,
    read with that persona's bearer token. The bodies are what a person or an agent sees.

    A persona's token the API rejects (401) makes the store unavailable: an empty read is not a
    clean one. A list that does not finish within MAX_PAGES makes it unavailable too.
    """

    origin: str
    tokens: Mapping[str, str]
    name: str = "api-reads"

    def blobs(self) -> Iterator[tuple[str, str]]:
        document = _control_plane()
        for persona, token in self.tokens.items():
            client = api.Client(self.origin, bearer=token)
            for path, item in document["paths"].items():
                operation = item.get("get")
                if operation is None or "{" in path:
                    continue
                required = [p for p in operation.get("parameters", []) if p.get("required")]
                if required:
                    continue
                status, body, truncated = _get_page(client, path)
                if status == 401:
                    raise StoreUnavailable(f"the API rejected {persona}'s token on GET {path}")
                if truncated:
                    raise StoreUnavailable(
                        f"GET {path} as {persona} has more than {MAX_PAGES} pages"
                    )
                if status == 200:
                    yield (
                        f"api:{persona} GET {path}",
                        json.dumps(body, sort_keys=True, default=str),
                    )


def _control_plane() -> dict[str, Any]:
    """The bundled control-plane contract, written to a temporary directory and removed with it."""
    with tempfile.TemporaryDirectory(prefix="kroker-qa-scan-") as scratch:
        output = Path(scratch) / "control-plane.yaml"
        bundle(root_for("control-plane"), output)
        return yaml.safe_load(output.read_text(encoding="utf-8"))


def _get_page(client: api.Client, path: str) -> tuple[int, Any, bool]:
    """(status, body, truncated): truncated when a cursor is still open after MAX_PAGES."""
    status, body = client.call("GET", path)
    for _ in range(MAX_PAGES):
        cursor = body.get("next_cursor") if isinstance(body, dict) else None
        if status != 200 or not cursor:
            return status, body, False
        status, body = client.call("GET", f"{path}?{urlencode({'cursor': cursor})}")
    cursor = body.get("next_cursor") if isinstance(body, dict) else None
    return status, body, bool(cursor)


@dataclass
class MemoryStore:
    """The memory store (Hindsight). Its read API is not pinned in the tree: the image's own API
    is not Kroker's contract, so the store is unavailable, and the scan says so."""

    name: str = "memory"

    def blobs(self) -> Iterator[tuple[str, str]]:
        raise StoreUnavailable(
            "the memory store's read API is not pinned in the tree; Hindsight's own API is not "
            "Kroker's contract (T611 / T606 pin the retain path)"
        )
