# The development environment: everything make validate needs, pinned.
# Dependabot keeps the base image current (.github/dependabot.yml).
FROM mcr.microsoft.com/devcontainers/base:ubuntu26.04

ARG GITLEAKS_VERSION=8.30.1
ARG GITLEAKS_SHA256=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      gnucobol3 gcobol-16 rustc cargo make git python3 python3-yaml python3-jsonschema python3-venv \
      pipx shellcheck curl ca-certificates \
 && rm -rf /var/lib/apt/lists/*

RUN curl -sSfL -o /tmp/gitleaks.tgz \
      "https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/gitleaks_${GITLEAKS_VERSION}_linux_x64.tar.gz" \
 && echo "${GITLEAKS_SHA256}  /tmp/gitleaks.tgz" | sha256sum -c - \
 && tar -xzf /tmp/gitleaks.tgz -C /usr/local/bin gitleaks \
 && rm /tmp/gitleaks.tgz

USER vscode
RUN pipx install pre-commit==4.7.0
ENV PATH="/home/vscode/.local/bin:${PATH}"
