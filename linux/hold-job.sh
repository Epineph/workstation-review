#!/usr/bin/env bash
# Optional launcher for a single foreground command already approved by the user.
# No agent or editor hook. Approval is handled by the caller before launch.
set -euo pipefail
IFS=$'\n\t'

function usage() {
  printf '%s\n' 'Usage: bash hold-job.sh JOB-LABEL -- COMMAND [ARG ...]' \
    'Request a separate local shutdown hold for one foreground job.' \
    'Use a short public label. Run only on a host with systemd-logind.'
}

if [[ ${1:-} == --help || ${1:-} == -h ]]; then
  usage
  exit 0
fi
if (($# < 3)) || [[ $2 != -- || ! $1 =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,47}$ ]]; then
  usage >&2
  exit 2
fi
label=$1
shift 2
command -v systemd-inhibit >/dev/null || {
  printf '%s\n' 'Cannot request a shutdown hold. Job was not started.' >&2
  exit 127
}

# One lock for this invocation only. Never cancel another process by name.
exec systemd-inhibit --no-ask-password --what=shutdown --mode=block \
  --who="job-$label-$$" --why="Running approved job $label" -- "$@"
