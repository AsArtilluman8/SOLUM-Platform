#!/usr/bin/env bash
# Phone-free Fluxter reference renders. Keep scene setup in the Orrery runner.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
exec bash "$here/../orrery/frames/run_fluxter_frames.sh" "$@"
