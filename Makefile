# Makefile to for TerraGrunt development
#
# Copyright © 2024 Translucent Computing Inc.

SHELL := /usr/bin/env bash

# Help target to display available commands
.PHONY: help
help:
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "\033[36m%-30s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# Start SSH Tunnel/Proxy
.PHONY: start_proxy
start_proxy: ## Start SSH Tunnel/Proxy
	@./scripts/start_ssh_tunnel.sh

# Stop SSH Tunnel/Proxy
.PHONY: stop_proxy
stop_proxy: ## Stop SSH Tunnel/Proxy
	@./scripts/stop_ssh_tunnel.sh
