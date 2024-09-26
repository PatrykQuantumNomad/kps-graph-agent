#!/usr/bin/env bash

# This script is designed to safely stop an SSH tunnel/proxy to a Bastion host.
# It checks for an existing SSH tunnel running on port 8888 and stops it gracefully.
#
# Copyright © 2024 Translucent Computing Inc.

# Bash safeties: exit on error, no unset variables, pipelines can't hide errors
set -o errexit
set -o nounset
set -o pipefail

TUNNEL_PORT="8888"

echo "Detecting SSH Bastion Tunnel/Proxy"

# Find the process ID (PID) of the SSH tunnel
pid=$(pgrep -f L${TUNNEL_PORT}:127.0.0.1:${TUNNEL_PORT})

if [[ -n "$pid" ]]; then
  echo "Detected a running SSH tunnel. Stopping proxy."

  # Send a SIGTERM first, allowing the process to terminate gracefully
  kill "$pid"

  # Wait a bit to see if the process terminates
  sleep 2

  # Check if the process is still running and force kill if necessary
  if kill -0 "$pid" 2> /dev/null; then
    echo "SSH tunnel did not terminate gracefully, force stopping."
    kill -9 "$pid"
  fi

  echo "SSH tunnel stopped."
else
  echo "No running SSH tunnel detected. Nothing to stop."
fi
