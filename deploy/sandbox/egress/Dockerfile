# The sandboxes' egress proxy (027 T208, FR-PLT-023): Squid, Ubuntu's build with OpenSSL.
#
# The proxy has to read the server name a sandbox sends inside a CONNECT tunnel and hold it to
# the allowlist: through a listed name that sits behind a shared edge (Cloudflare, GitHub Pages) a
# tunnel otherwise reaches hosts that are on no list (measured; the review of round 1, C1). Only
# Squid's OpenSSL build can; the GnuTLS build of the stock image cannot, and that is why an image
# is built here. The base is pinned by digest and Squid by the version of its package: when the
# archive moves on, the build fails by name, and the pin moves in a reviewed change, not quietly
# at an install.
FROM ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09
RUN apt-get update && \
    apt-get install -y --no-install-recommends squid-openssl=6.14-0ubuntu0.24.04.5 squid-common=6.14-0ubuntu0.24.04.5 && \
    rm -rf /var/lib/apt/lists/*
COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod 0755 /usr/local/bin/entrypoint.sh
# The package's own user (uid 13): the configuration and the allowlist are mounted, read-only, by
# the compose file, and nothing of this image is written at run time.
USER proxy
EXPOSE 3128
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
