#!/usr/bin/env bash
# Measure OmniVLA-edge on the car's Pi (issue #661, docs/dev/driving-model.md). Run it on the lab
# desktop:
#   ./scripts/driving_model/measure_on_pi.sh            (the car: raspbot1)
# It moves nothing. Everything it puts on the Pi is in one new folder in the Pi's home folder, and
# it deletes that folder at the end.
set -euo pipefail

PI="${1:-raspbot1}"
FOLDER="lab-os-driving-model-test"
NEED_MB=3000 # it used 1700 on the lab desktop
HERE="$(cd "$(dirname "$0")" && pwd)"

ssh -o ConnectTimeout=10 "$PI" true || { echo "$PI does not answer. Is it on?"; exit 1; }
free_mb="$(ssh "$PI" 'df -Pm "$HOME" | awk "NR==2 {print \$4}"')"
if [ "$free_mb" -lt "$NEED_MB" ]; then
    echo "$PI has $free_mb MB of free storage. The test needs $NEED_MB MB. Delete something on it first."
    exit 1
fi
if ! ssh "$PI" "mkdir $FOLDER"; then
    echo "The folder $FOLDER is already on $PI: another test runs, or one stopped early."
    exit 1
fi
trap 'ssh "$PI" "rm -rf $FOLDER" && echo "Deleted the test folder on $PI."' EXIT

rsync -a "$HERE/omnivla_edge.py" "$HERE/measure.py" "$PI:$FOLDER/"
echo "Installing the test on $PI. This takes some minutes."
ssh "$PI" "FOLDER=$FOLDER bash -s" <<'EOF'
set -euo pipefail
cd "$HOME/$FOLDER"
mkdir tmp
export UV_CACHE_DIR="$PWD/uv-cache" UV_PYTHON_INSTALL_DIR="$PWD/python" TMPDIR="$PWD/tmp"
export UV_UNMANAGED_INSTALL="$PWD/bin" LAB_OS_DRIVING_MODEL="$PWD/model"
curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1
timeout 3000 ./bin/uv run --quiet --managed-python --script measure.py </dev/null
du -sm . | awk '{print "Storage of the test: " $1 " MB"}'
if command -v vcgencmd >/dev/null; then
    echo "Slowed down by heat or low power (0x0: no): $(vcgencmd get_throttled)"
fi
EOF
