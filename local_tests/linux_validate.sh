#!/usr/bin/env bash
# Real Linux checks for the browser-PDF launch fallback. Run inside a python:3.13-slim container
# with the PyDR checkout mounted read-only at /src. The slim image has no browser libraries, so the
# first phase covers a host that is missing them; the second phase installs them.
set -euo pipefail

mkdir -p /work
tar -C /src --exclude=.venv --exclude=.git --exclude=node_modules --exclude='adr_scen_*' -cf - . \
  | tar -C /work -xf -
cd /work

# The build hook shells out to git; the copy has no .git, so give the version lookup a fixed value.
apt-get update -qq
apt-get install -y -qq git > /dev/null
export SETUPTOOLS_SCM_PRETEND_VERSION=1.0.0rc5.dev0
python -m venv /v164
/v164/bin/pip install -q /work
/v164/bin/python -c "import playwright, importlib.metadata as m; print('playwright', m.version('playwright'))"

python -m venv /v160
/v160/bin/pip install -q playwright==1.60.0
PLAYWRIGHT_BROWSERS_PATH=/pw/new /v164/bin/python -m playwright install chromium-headless-shell
PLAYWRIGHT_BROWSERS_PATH=/pw/old /v160/bin/python -m playwright install chromium-headless-shell
ls /pw/new /pw/old

export PW_NEW_DIR=/pw/new PW_OLD_DIR=/pw/old

echo "########## PHASE 1: host without browser libraries"
/v164/bin/python local_tests/test_real_world_launch_checks.py || true

echo "########## installing browser libraries"
apt-get update -qq
/v164/bin/python -m playwright install-deps chromium-headless-shell > /tmp/install-deps.log 2>&1 \
  || { tail -20 /tmp/install-deps.log; exit 1; }

echo "########## PHASE 2: host with browser libraries"
/v164/bin/python local_tests/test_real_world_launch_checks.py
