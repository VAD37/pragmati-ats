#!/usr/bin/env python3
"""Write the private Silico pilot stack using local images and an owner-only gateway login."""

from __future__ import annotations

import argparse
import os
import re
import secrets
import subprocess
from pathlib import Path

from private_pilot import (
    DEFAULT_PORT,
    DEFAULT_PROJECT,
    DEFAULT_STATE,
    loopback_origin,
    private_state,
    read_stack_env,
    write_private,
)

COMPOSE = """name: ${PILOT_PROJECT:?}
services:
  db:
    image: postgres:16
    pull_policy: never
    environment:
      POSTGRES_USER: ats
      POSTGRES_DB: private_silico
      POSTGRES_PASSWORD: ${PILOT_DB_PASSWORD:?}
    healthcheck:
      test: ["CMD", "pg_isready", "-U", "ats", "-d", "private_silico"]
      interval: 2s
      timeout: 3s
      retries: 30
    volumes:
      - data:/var/lib/postgresql/data
  api:
    image: ${PILOT_API_IMAGE:?}
    pull_policy: never
    depends_on:
      db:
        condition: service_healthy
    environment:
      ATS_TENANT: silico
      ATS_AUTH_MODE: demo
      ATS_AI: mock
      ATS_AUTOMATED_AI: "off"
      ATS_MANUAL_SECOND_AI: "on"
      ATS_PROBE_LOOP: "0"
      PUBLIC_URL: "${PILOT_ORIGIN:?}"
      ATS_SIBLING_URL: "${PILOT_ORIGIN:?}"
      DATABASE_URL: postgresql://ats@db:5432/private_silico
      PGPASSWORD: ${PILOT_DB_PASSWORD:?}
      APP_SECRET_KEY: ${PILOT_APP_SECRET_KEY:?}
    command: ["uvicorn", "ats_core.app:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
    healthcheck:
      interval: 2s
      timeout: 3s
      retries: 30
  web:
    image: caddy:2
    pull_policy: never
    depends_on:
      api:
        condition: service_healthy
    volumes:
      - type: bind
        source: ./Caddyfile
        target: /etc/caddy/Caddyfile
        read_only: true
        bind: {create_host_path: false}
      - type: bind
        source: ./dist
        target: /srv/www
        read_only: true
        bind: {create_host_path: false}
    ports:
      - "127.0.0.1:${PILOT_PORT:?}:80"
    networks: [default, gateway]
networks:
  default:
    internal: true
  gateway: {}
volumes:
  data:
"""

CADDY = """{
    auto_https off
    admin off
}

:80 {
    @local host 127.0.0.1
    handle @local {
        basic_auth {
            owner PASSWORD_HASH
        }
        header {
            Cache-Control "private, no-store"
            Referrer-Policy "no-referrer"
            X-Content-Type-Options "nosniff"
            X-Robots-Tag "noindex, nofollow"
            Content-Security-Policy "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; frame-src blob:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        }
        handle /api/* {
            request_body {
                max_size 56MB
            }
            reverse_proxy api:8000 {
                header_up -Authorization
                header_up -CF-Access-Jwt-Assertion
            }
        }
        handle /assets/* {
            root * /srv/www
            file_server
        }
        handle {
            root * /srv/www
            rewrite * /index.html
            file_server
        }
    }
    respond 421
}
"""


def configure(state: Path, image: str, build_id: str, port: int | None, project: str | None, update: bool) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_.:/@-]+", image) or not re.fullmatch(r"[A-Za-z0-9_.-]+", build_id):
        raise ValueError("Use a local image reference and a simple build ID.")
    config = ("stack.env", "Caddyfile", "compose.yml", "owner-password")
    existing = [(state / name).is_file() for name in config]
    if update:
        if not all(existing):
            raise ValueError("The existing private stack configuration is incomplete.")
        env = read_stack_env(state)
        password = (state / "owner-password").read_text(encoding="utf-8").strip()
        current_project = env.get("PILOT_PROJECT", DEFAULT_PROJECT)
        if project is not None and project != current_project:
            raise ValueError("The project name must stay fixed when retaining the enrolled database.")
        port = port if port is not None else int(env["PILOT_PORT"])
        project = current_project
    else:
        if any(existing):
            raise ValueError("The private stack already has configuration. Use --update to retain its login and database.")
        env = {
            "PILOT_DB_PASSWORD": secrets.token_hex(24),
            "PILOT_APP_SECRET_KEY": secrets.token_hex(32),
        }
        password = secrets.token_urlsafe(24)
        port = port if port is not None else DEFAULT_PORT
        project = project if project is not None else DEFAULT_PROJECT
    if not re.fullmatch(r"ats[a-z0-9_-]*", project):
        raise ValueError("Choose a private Compose project name starting with ats.")
    origin = loopback_origin(port)
    env.update(PILOT_PROJECT=project, PILOT_API_IMAGE=image, PILOT_BUILD_ID=build_id,
               PILOT_PORT=str(port), PILOT_ORIGIN=origin)
    result = subprocess.run(["htpasswd", "-niBC", "10", "owner"], input=password + "\n",
                            capture_output=True, text=True, check=True)
    hash_value = result.stdout.strip().split(":", 1)[1]
    write_private(state / "stack.env", "".join(f"{key}={value}\n" for key, value in env.items()))
    write_private(state / "Caddyfile", CADDY.replace("PASSWORD_HASH", hash_value))
    write_private(state / "compose.yml", COMPOSE)
    if not update:
        write_private(state / "owner-password", password + "\n")
    print(f"Private stack configuration prepared for {origin}.")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--api-image", required=True)
    parser.add_argument("--build-id", required=True)
    parser.add_argument("--port", type=int)
    parser.add_argument("--project")
    parser.add_argument("--update", action="store_true")
    args = parser.parse_args()
    configure(private_state(args.state), args.api_image, args.build_id, args.port, args.project, args.update)
