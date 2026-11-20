PY ?= python
TASKS = $(PY) scripts/tasks.py

.PHONY: setup dev audit lint test-api test-web test-e2e test-all build seed verify hooks

setup:    ; $(TASKS) setup
dev:      ; $(TASKS) dev
audit:    ; $(TASKS) audit
lint:     ; $(TASKS) lint
test-api: ; $(TASKS) test-api
test-web: ; $(TASKS) test-web
test-e2e: ; $(TASKS) test-e2e
test-all: ; $(TASKS) test-all
build:    ; $(TASKS) build
seed:     ; $(TASKS) seed
verify: ; $(TASKS) verify
hooks: ; $(TASKS) hooks
