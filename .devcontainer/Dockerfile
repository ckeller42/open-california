# The dev container (VS Code "Reopen in Container", Codespaces, `devcontainer up`): the CI C toolchain of
# tools/docker/linux.Dockerfile (Ubuntu 24.04, gcc 13 + the -m32 multilib, Python 3.12 + requirements-dev.txt)
# plus the docs toolchain of docs/Dockerfile (doxygen, Python 3.13 + docs/requirements.txt in /opt/docs).
# Keep the apt list and the Python versions in step with those two files.
# Not here: USB flashing of the ESP (Docker cannot pass USB through on macOS: flash on the host),
# the real-BlueZ pairing tests (a VM, tests/realstack), the iOS app (Xcode).
FROM --platform=linux/amd64 ubuntu:24.04
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      gcc-multilib g++-multilib git make python3 python3-pip doxygen ca-certificates \
 && rm -rf /var/lib/apt/lists/*
COPY requirements-dev.txt /tmp/requirements-dev.txt
RUN pip install --no-cache-dir --break-system-packages -r /tmp/requirements-dev.txt
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv
ENV UV_PYTHON_INSTALL_DIR=/opt/uv-python
COPY docs/requirements.txt /tmp/docs-requirements.txt
RUN uv venv -p 3.13 /opt/docs && uv pip install --no-cache -p /opt/docs/bin/python -r /tmp/docs-requirements.txt
ENV PYTHONDONTWRITEBYTECODE=1
