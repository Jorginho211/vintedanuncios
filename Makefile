SHELL := /bin/bash
DC := docker compose
ACCOUNT ?=
SPEED ?= 1.0

.PHONY: help up down build logs publish reply record replay check-session

help:
	@printf "Uso:\n"
	@printf "  make up\n"
	@printf "  make publish ACCOUNT=CuentaA\n"
	@printf "  make reply   ACCOUNT=CuentaA\n"
	@printf "  make record  ACCOUNT=CuentaA\n"
	@printf "  make replay  ACCOUNT=CuentaA [SPEED=1.0]\n"
	@printf "  make check-session ACCOUNT=CuentaA\n"
	@printf "  make logs\n"

up:
	$(DC) up -d

down:
	$(DC) down

build:
	$(DC) build

logs:
	$(DC) logs -f vinted

publish:
	@test -n "$(ACCOUNT)" || (echo "Falta ACCOUNT=CuentaA" >&2; exit 1)
	$(DC) run --rm vinted publish --publish --account "$(ACCOUNT)"

reply:
	@test -n "$(ACCOUNT)" || (echo "Falta ACCOUNT=CuentaA" >&2; exit 1)
	$(DC) run --rm vinted reply --publish --account "$(ACCOUNT)"

record:
	@test -n "$(ACCOUNT)" || (echo "Falta ACCOUNT=CuentaA" >&2; exit 1)
	$(DC) exec -it selenium vinted-record "$(ACCOUNT)"

replay:
	@test -n "$(ACCOUNT)" || (echo "Falta ACCOUNT=CuentaA" >&2; exit 1)
	$(DC) exec -it selenium vinted-replay "$(ACCOUNT)" --speed "$(SPEED)"

check-session:
	@test -n "$(ACCOUNT)" || (echo "Falta ACCOUNT=CuentaA" >&2; exit 1)
	$(DC) run --rm -it vinted check-session "$(ACCOUNT)"
