# The prod stack's Temporal server with its authorizer (027 T216): built from the server's own
# module at the pinned version, so no Go is needed on the host, and put over the stock binary of
# the same release. The build context is this directory.
FROM golang:1.26-alpine@sha256:4d2cf55d41880773be5cf6ad35fbdd53d3555d44e476a7892594482eac973bbe AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY *.go ./
# The cache mount keeps compiled packages between builds: a cold build of the server takes a long
# time, an edit of the policy seconds. The tags are one for both, so the packages compile once.
RUN --mount=type=cache,target=/root/.cache/go-build \
    CGO_ENABLED=0 go test -tags disable_grpc_modules ./... \
 && CGO_ENABLED=0 go build -trimpath -tags disable_grpc_modules -ldflags='-s -w' -o /out/temporal-server .

FROM temporalio/server:1.32.3
COPY --from=build --chmod=0755 /out/temporal-server /usr/local/bin/temporal-server
