#!/bin/sh
# The egress proxy's start (027 T208): Squid's certificate database, then Squid in the foreground.
#
# Squid starts its certificate helpers whatever the rules say, and dies without the database they
# read (measured). /run is memory (the compose file's tmpfs, the package user's own): the database
# is made there at each start, it is nothing a sandbox sees, and nothing of it outlives the
# container. The helper makes the directory itself and refuses one that is there, so nothing here
# makes it first (measured: a made directory was a proxy that exited at once).
#
# -N: in the foreground, and no children, so the engine's stop reaches Squid itself. -f: this
# configuration alone; the image's own allows every private network. -Y: synchronous writes to
# the logs. -C: no fatal signal caught, so a stop is a stop.
set -eu
/usr/lib/squid/security_file_certgen -c -s /run/squid/ssl_db -M 4MB
exec /usr/sbin/squid -N -f /etc/squid/squid.conf -NYC
