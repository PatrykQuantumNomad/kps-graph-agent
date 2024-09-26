#!/usr/bin/env bash

# This script is designed to establish an SSH tunnel/proxy to a Bastion host.
# It retrieves the SSH command from a Terraform state file stored in a GCS bucket.
# If an SSH tunnel is not already running, it starts a new one.
#
# Copyright © 2024 Translucent Computing Inc.

# Bash safeties: exit on error, no unset variables, pipelines can't hide errors
set -o errexit
set -o nounset
set -o pipefail

# Set Variables
BUCKET_NAME="tc-tekstack-kps-terraform-state-bucket"
STATE_FILE_PATH="bastion/prod/default.tfstate"
OUTPUT_KEY="bastion_ssh_command"
TUNNEL_PORT="8888"

# Function to check if a command exists
command_exists() {
  type "$1" &> /dev/null
}

# Check if required commands are installed
if ! command_exists gsutil || ! command_exists jq; then
  echo "Error: Required command(s) 'gsutil' and/or 'jq' are not installed." >&2
  exit 1
fi

echo "Detecting SSH Bastion Tunnel/Proxy"

# Check if an SSH tunnel is already running
if [[ ! "$(pgrep -f L${TUNNEL_PORT}:127.0.0.1:${TUNNEL_PORT})" ]]; then
  echo "Did not detect a running SSH tunnel. Opening a new one."

  # Try to retrieve the SSH command from the state file
  if ! bastion_ssh_command=$(gsutil cat gs://${BUCKET_NAME}/${STATE_FILE_PATH} | jq -r ".outputs.${OUTPUT_KEY}.value"); then
    echo "Error: Unable to retrieve SSH command from Terraform state." >&2
    exit 1
  fi

  # Safety check for SSH command structure
  if [[ ! $bastion_ssh_command == *"gcloud compute ssh"* ]]; then
    echo "Error: Retrieved command does not look like an SSH command." >&2
    exit 1
  fi

  # Execute the command
  eval "${bastion_ssh_command}"
  echo "SSH Tunnel/Proxy is now running."
else
  echo "Detected a running SSH tunnel. Skipping."
fi
