#!/bin/bash
# Build step: the pinned OpenCode binary (npm package opencode-linux-x64, checked by its
# sha512 from the npm registry) and the Python venv for serve.py and task_mcp.py.
set -euo pipefail
OC_VERSION=1.19.6
OC_URL=https://registry.npmjs.org/opencode-linux-x64/-/opencode-linux-x64-${OC_VERSION}.tgz
OC_SHA512=494412d36deee3afb6fb03147a3d429bc5521691d477673a70ee26dabeecb9168282b7488d1d625ebede6e5df5c5bfe01f36984bae719e3d5fc51a87a73854d4
curl -fsSL "$OC_URL" -o /tmp/opencode.tgz
echo "$OC_SHA512  /tmp/opencode.tgz" | sha512sum -c -
mkdir -p /opt/harness/bin /tmp/opencode
tar -xzf /tmp/opencode.tgz -C /tmp/opencode package/bin/opencode
mv /tmp/opencode/package/bin/opencode /opt/harness/bin/opencode
chmod 755 /opt/harness/bin/opencode
rm -rf /tmp/opencode.tgz /tmp/opencode
uv venv --python 3.12 /opt/harness/venv
uv pip install --python /opt/harness/venv/bin/python -r "$(dirname "$0")/requirements.txt"
