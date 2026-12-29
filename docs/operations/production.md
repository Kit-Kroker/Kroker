# Production: the `prod` profile

This page is the runbook for one Kroker installation on the `prod` profile: how it is
installed, how it is backed up, how it is upgraded, and what to read when a service is not
healthy. Two commands carry most of it,
[install.sh](../../deploy/scripts/install.sh) and
[upgrade.sh](../../deploy/scripts/upgrade.sh). Both refuse before they change anything, name
what is missing, and never print the value of a variable of the environment file.

## The three profiles

`src/sdlc/profile.py` names three profiles, and `KROKER_PROFILE` selects one: unset is `dev`.

| Profile | Compose file              | Environment file | What it runs on                                                                   | How it is started                                             |
| ------- | ------------------------- | ---------------- | --------------------------------------------------------------------------------- | ------------------------------------------------------------- |
| `dev`   | `docker-compose.yml`      | `.env`           | the Temporal development server, files on the host                                | `docker compose up -d`, as the [README](../../README.md) says |
| `prod`  | `docker-compose.prod.yml` | `.env.prod`      | Postgres, the RustFS object store, Temporal on Postgres, TLS between the services | `deploy/scripts/install.sh`                                   |
| `idp`   | none yet                  | none yet         | the bundled identity provider                                                     | nothing: no service carries it until Keycloak lands (T407)    |

`install.sh` and `upgrade.sh` serve the `prod` profile. Given `--profile dev` or
`--profile idp`, `install.sh` exits 2 and says which command belongs to that profile, so that
a workstation stack is never upgraded by a command written for durable stores.

## What an install needs

**Docker, with its compose plugin.** Both scripts check `docker info` and
`docker compose version` before they start. The versions this runbook was measured on are
Docker with the containerd image store and Compose 5.8.1.

**Memory.** A full stack at rest takes about 2.3 GiB. Hindsight alone takes about 1.5 GiB, and
each worker about 250 MiB.

**Two ports.** Only the edge publishes ports: `KROKER_HTTP_PORT` and `KROKER_HTTPS_PORT`
(80 and 443 by default) on `KROKER_EDGE_BIND` (127.0.0.1 by default, so that nothing is
reachable from another machine until you say so).

**One directory, the install directory.** It holds the compose file, `deploy/`, and the
environment file under exactly the name `.env.prod`. The name is not a convention here: the
compose hands `.env.prod` to Hindsight and to the two workers by that name
(`docker-compose.prod.yml:404`, `:464`, `:517`), and that is how the model keys reach a worker.
An environment file kept under another name reaches variable substitution alone, and a worker
that finds no key refuses to boot. `install.sh` refuses such a file and says why.

Start from [.env.prod.example](../../.env.prod.example): copy it to `.env.prod` (git ignores
it) and fill in every empty variable. The passwords are the stack's own; the three keys at the
end are the ones the shipped registry's roles need today (`.env.prod.example:108-114`). Which
keys a worker needs is the registry's to say, so `install.sh` does not keep a list: before it
starts anything it runs the doctor's own check of the provider keys
(`src/sdlc/doctor/checks.py`, `check_provider_keys`) inside the stack's image with the stack's
environment. A missing key stops the install there, named, with nothing started.

**The images.** By default `install.sh` pulls them: the five pinned images from their registries
and the kroker image from `ghcr.io/kit-kroker/kroker-worker` at the tag `KROKER_IMAGE_TAG`
(`latest` by default). A private registry needs `docker login` first. To build the kroker image
from the checkout instead, give `--build`. One image is always built from the checkout, the
egress proxy's (`deploy/sandbox/egress/Dockerfile`, 027 T208): it is Squid's build against
OpenSSL, no registry has it, and the first install of a release needs the checkout for it
([`deploy/sandbox/egress/README.md`](../../deploy/sandbox/egress/README.md)).
The Temporal server with its authorizer (`deploy/temporal/authorizer/`, 027 T216) is built from
the checkout the same way, and no registry has it either. Its first build compiles the server from
source: expect tens of minutes, a few gigabytes of build cache and access to the Go module proxy.
Later builds reuse the cache.
The images of the API server (`kroker-server`, `Dockerfile` target `server`, 027 T401) and of the
data-plane gateway (`kroker-gateway`, target `gateway`, 027 T403) are built from the checkout too;
no registry has them yet.

**For the daily backup**, which is not scheduled until you schedule it: a directory on storage
you encrypt, and a certificate made off the stack, to which the backup seals the environment
file. Make the pair anywhere except on the stack, and keep the key off it:

```bash
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 3650 \
  -keyout recipient.key -out recipient.crt -subj "/CN=kroker-backup-recipient"
```

## Install

From the install directory:

```bash
deploy/scripts/install.sh
```

The script goes in this order, and stops at the first thing that is wrong.

1. It refuses, with exit 2, on anything it can check without Docker: an environment file it
   cannot read or that is named otherwise, an empty variable the stack needs (every name on one
   line, never a value; Hindsight's key among them, because the compose names it), a missing
   Docker.
2. On a stack that is already installed and healthy it stops here, before any image is fetched.
3. It pulls the images, or builds the kroker image with `--build`, or with `--no-pull` uses the
   images already on the host and pulls nothing. In the first two it builds the egress proxy's,
   the Temporal server's, the API server's and the gateway's images from the checkout; with `--no-pull` they must
   be on the host too, and the script names the command that builds each. It also reads that the workers are told of the sandboxes'
   network under the name the engine gives it in this project (`KROKER_SANDBOX_EGRESS_NETWORK`):
   told another name, they would refuse every sandbox.
4. It asks the image whether the agent keys are in place (above). A refusal here starts nothing
   and leaves nothing behind: no container, no volume.
5. It brings the whole stack up in one command and waits until every service is healthy: the
   seven one-shot jobs at exit 0 and the eight long-running services reporting healthy (the
   egress proxy among them since 027 T208: healthy when it refuses). It
   names no service on that command; a half-finished install is resumed by running the script
   again.
6. It prints one line per service, then runs the token-free demo once through the
   `worker-core` service. The demo spends no model token: it proves Temporal, the board on
   Postgres and the object store end to end, and it leaves one closed demo run behind. Skip it
   with `--no-smoke`.
7. It prints where the edge answers and the last line, `install: OK`.

Measured on one host on 2026-12-16, the images already present: about 90 seconds from nothing
to a passed smoke run. On a stack that is already installed and healthy the script starts
nothing, fetches nothing, and says so. The order matters: a run that pulled first would move
the tag `latest` names, and under the containerd image store an image whose last tag moves
leaves no record, which would cost the stack the image an upgrade rolls back to. New code
reaches a running stack through `upgrade.sh`, never through a second install.

The exit codes are the same for both scripts: 0 done, 1 a step failed (the containers are left
as they are, so that `docker compose ... ps -a` and `... logs` can say what happened), 2 a
usage error or a precondition not met.

## The daily backup, and a restore

[backup.sh](../../deploy/scripts/backup.sh) takes one backup set of the stack: the five
databases, the six buckets of the object store, and the environment file sealed to the
recipient certificate. Its header says what a set holds. A dump taken while the writers write
is not a backup, so it stops the four writers (`temporal`, `hindsight`, `worker-core`,
`worker-harness`) for the duration: measured at about 35 seconds on a full stack.

The schedule is two systemd units in `deploy/systemd/`: a timer that fires daily at 03:00 and
catches up a run the host slept through. No script of this repository runs `sudo`, so the
install renders the units for this installation and prints the three commands that install
them:

```bash
deploy/scripts/install.sh units /tmp/kroker-units --backup-dir /var/lib/kroker/backups
```

With `KROKER_BACKUP_RECIPIENT_CERT` exported, the rendered `backup.env` holds it. The three
printed lines put the two units under `/etc/systemd/system/`, the environment file under
`/etc/kroker/`, and enable the timer. The unit has no `User=` line: the timer runs as root and
its sets belong to root. On a host without systemd, the cron line is in `backup.sh`'s header.

Three things a set never holds, by design: the `pki` volume (a fresh stack issues its own
authority, and a backup must not duplicate private keys), the edge's two volumes, and the four
worker volumes, which hold working state and not stores.

A restore lands on a stack that already has its roles, its schema and its buckets, so it has
two phases, and [restore.sh](../../deploy/scripts/restore.sh) does the second: bring the stores
and their one-shot jobs up, run `restore.sh` on a set, then bring the rest up. The script's
header gives the three commands. It needs the private key of the recipient certificate, which
no backup carries and which must never be on the stack; it verifies every checksum before it
touches anything; and it writes the opened environment file beside the stack's, never over it.

## Upgrade

From the install directory:

```bash
KROKER_BACKUP_DIR=/var/lib/kroker/backups \
KROKER_BACKUP_RECIPIENT_CERT=/etc/kroker/recipient.crt \
deploy/scripts/upgrade.sh
```

Both variables are required: the upgrade takes a backup first, always (NFR-P7-10). There is no
flag that skips it. The order is the requirement's own.

1. The writers that are running are remembered, by container.
2. The image they run is tagged `<its repository>:rollback-<UTC time>`. This happens before
   anything moves the image's name, because under the containerd image store an image whose
   last tag moves leaves no record: tagged first, it can be gone back to; not tagged, it is
   gone. Each upgrade keeps one such tag; remove the ones you no longer need with
   `docker image rm <tag>`.
3. The images are pulled (the default), built from the checkout with `--build`, or with
   `--no-pull` taken as they are on the host. The egress proxy's image is built from the
   checkout in the first two (027 T208), and its previous image is kept under a `rollback-`
   tag as the kroker image's is. The Temporal server's image is built there too (027 T216), with
   no rollback tag: going back means building it from the earlier checkout. Then it reads that the workers are told of the sandboxes'
   network under the name the engine gives it, as the install does. A failure here changes
   nothing: the stack runs on as before.
4. The backup runs (`backup.sh ... --leave-stopped`), and the writers stay down.
5. The migration job runs once, with the new image (`src/kroker_migrate/runner.py`: one
   transaction per version, a ledger row with each, forward only).
6. The stack restarts onto the new images in one command that waits for health. It is an
   ordered restart: the four services on the kroker image get new containers, the egress
   proxy gets a new one when its own image changed (it is rebuilt when anything is fetched,
   and it is named by `KROKER_IMAGE_TAG` too), and every other service keeps its container
   unless its own configuration changed.
7. The smoke run, unless `--no-smoke`.

**What is down, and for how long.** The four writers are down from the backup to the restart.
Measured on one host on 2026-12-16: about 35 seconds for the backup, a second or two for a
migration with nothing to apply, and under a minute for the restart; under two minutes for the
whole upgrade with the smoke run. The stores and the edge keep serving meanwhile.

**Three outcomes.**

- _The migration fails._ The upgrade exits 1, prints the job's own diagnostic line, and starts
  the remembered containers again: the previous version is running, on the same containers and
  the same image, and it is healthy again within about a minute. The restart goes through
  `docker start` of each container and never through compose's `start` command, which would
  re-run the failed job to satisfy a dependency and so start nothing. The backup set and the
  rollback tag are named in the output.
- _The restart fails._ The migration has already happened, so the upgrade does not roll back:
  the schema is forward and the job has no down path. It exits 1, prints the state of every
  service, and names the rollback tag. Read `docker compose ... logs` for the service that is
  not healthy.
- _The smoke run fails._ The new version is up and stays up; the upgrade exits 1 and names the
  rollback tag.

**Going back.** A successful upgrade prints the two lines that put the previous image back
(and a third for the egress proxy's image, when the upgrade rebuilt it under its name):

```bash
docker tag ghcr.io/kit-kroker/kroker-worker:rollback-<time> ghcr.io/kit-kroker/kroker-worker:<tag>
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --no-build --pull never --wait
```

They run the previous image on the migrated schema. That is safe only when every migration of
the upgrade keeps the previous version's code working. No rule of this repository guarantees
it today, so read the version files the upgrade added before you go back. After a failed
migration you do not need these lines: the previous version is already running.

Only one upgrade runs at a time on a stack. A second one exits 2 and names the process of the
first.

## When a service is not healthy

Both scripts leave the containers as they are when the stack does not come up healthy, and
print the state of every service. From the install directory:

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml ps -a
docker compose --env-file .env.prod -f docker-compose.prod.yml logs worker-core
```

`ps` without `-a` hides the one-shot jobs, so `-a` is the one that shows whether a job exited
with an error. Three causes are worth knowing because their symptoms point elsewhere:

- **A worker restarts again and again.** Its log names the variable it needs. A worker built
  from this tree refuses to boot without a key its roles declare, and the name in the log is
  the one to set in `.env.prod`.
- **Everything is set and still no key reaches the worker.** The environment file is not
  named `.env.prod`, or it is not in the install directory.
- **`up --wait` fails while every service looks healthy.** A service was named on the command.
  With named services Compose returns an error as soon as a named one-shot job exits, even at
  exit 0. Name none, as both scripts do.

## From the registry or from source

`KROKER_IMAGE_TAG` in `.env.prod` names the kroker image (`.env.prod.example:23`). The release
workflow publishes one per `v*` tag, as `X.Y.Z` and as `latest`. The egress proxy's image is
named by the same variable and built from the checkout: the workflow does not publish it yet
(`deploy/sandbox/egress/README.md`). Two ways of installing follow from that.

- **From the registry.** Keep `latest`, or pin a version. Pinning is the safer of the two: with
  a version tag, the previous image keeps its own name across an upgrade, and the rollback tag
  the upgrade makes is a second name for something that was already kept.
- **From this checkout.** `--build` builds the kroker image from the tree (about three seconds
  when the layers are cached; minutes cold) and tags it under the same name. `--no-pull` is
  for an image already on the host, one loaded by hand: nothing is fetched. If a new image is
  loaded under a name an older image holds, tag the older one first, or there is nothing to go
  back to: `upgrade.sh` prints that when it finds it.

Not built, and stated so that nobody looks for it: a restart without interruption (it needs
more than one replica of a worker), a down migration, an uninstall command, and any pruning of
rollback tags.

## Mail settings for the invite email (none today)

The `idp` profile invites people by email (AS-ID-06): a person is invited through
`projects_inviteMember`, receives the invite by email, and signs in with a local account
through the same sign-in flow as everyone else. Nothing in this repository sends that email
today. The prod compose file and [.env.prod.example](../../.env.prod.example) expose no mail
setting, no service of the stack holds a relay's credentials, and the identity provider itself
is not built yet (the QA track's install drill, Q501, waits on T117, T407 and T412).

What an SMTP relay needs before the email leg can run. No variable name is fixed yet, because
no code reads one; these are the settings the sender will need, and this page carries their
names the day they exist:

- the relay's host and port;
- how the connection is protected: TLS from the first byte, or STARTTLS after the greeting, or
  nothing, which is acceptable only inside a private network;
- the relay's account and its secret, the secret treated like every other in `.env.prod` and
  never printed;
- the address the invites come from, and the name shown beside it.

Until they are documented here, Q501 records its email leg as not run and still proves the flow
by its link leg: the person invited through `projects_inviteMember` follows the invite link and
signs in with a local account. Once this section names the settings, the drill catches the email
itself with an SMTP sink (`tests/qa_track/stack/smtp_sink.py`) and runs the email leg too.
