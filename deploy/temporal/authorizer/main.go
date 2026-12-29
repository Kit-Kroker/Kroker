// The prod stack's Temporal server (027 T216, FR-PLT-012/034): temporalio/server 1.32.3 with one
// addition, an authorizer keyed on the client certificate (policy.go). The stock binary can only be
// given the built-in authorizers, so the server is built here from its own module.
package main

import (
	"fmt"
	"os"
	"strings"

	"go.temporal.io/server/common/authorization"
	"go.temporal.io/server/common/config"
	"go.temporal.io/server/common/headers"
	"go.temporal.io/server/common/log"
	_ "go.temporal.io/server/common/persistence/sql/sqlplugin/postgresql"
	"go.temporal.io/server/temporal"
)

func main() {
	if err := run(os.Args[1:]); err != nil {
		fmt.Fprintln(os.Stderr, "temporal-server:", err)
		os.Exit(1)
	}
}

// run serves what the image's entrypoint asks for: `temporal-server start`.
func run(args []string) error {
	if len(args) == 1 && args[0] == "--version" {
		fmt.Println("temporal version", headers.ServerVersion)
		return nil
	}
	if len(args) != 1 || args[0] != "start" {
		return fmt.Errorf("usage: temporal-server start | --version")
	}
	cfg, err := config.Load(config.WithEmbedded())
	if err != nil {
		return fmt.Errorf("unable to load configuration: %w", err)
	}
	logger := log.NewZapLogger(log.BuildZapLogger(cfg.Log))
	policy, err := newPolicy(os.Getenv("TEMPORAL_NAMESPACE"), os.Getenv("KROKER_HARNESS_QUEUE"), logger)
	if err != nil {
		return err
	}
	services := temporal.DefaultServices
	if named := os.Getenv("TEMPORAL_SERVICES"); named != "" {
		services = strings.Split(named, ",")
	}
	server, err := temporal.NewServer(
		temporal.ForServices(services),
		temporal.WithConfig(cfg),
		temporal.WithLogger(logger),
		temporal.InterruptOn(temporal.InterruptCh()),
		temporal.WithAuthorizer(policy),
		temporal.WithClaimMapper(func(*config.Config) authorization.ClaimMapper { return certificateNames{} }),
	)
	if err != nil {
		return fmt.Errorf("unable to create the server: %w", err)
	}
	return server.Start()
}
