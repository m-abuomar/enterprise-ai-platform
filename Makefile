.PHONY: help build up up-dbs down logs ps clean check-mount shell venv test test-fast check-ollama check-chroma check-qdrant check-pgvector rag-demo rag-query rag-eval compare-dbs persistence-check reset-db measure-chunking oci-plan oci-apply oci-output oci-verify compute-output compute-ssh azure-plan azure-apply azure-output deploy-bootstrap deploy-image deploy-sync deploy-up deploy-index deploy-cache-fill deploy-rag-query deploy-agent-ask deploy-multi-agent-ask deploy-multi-agent-mcp-ask deploy-mcp-ask smoke deploy-status deploy-down deploy-stack deploy-smoke vm-launch vm-terminate vm-ip vm-env mcp-hello-server mcp-hello-client mcp-inspect mcp-server mcp-ask mcp-resources mcp-end-to-end agent-ask multi-agent-ask multi-agent-mcp-ask hf-cache-fill deploy-mcp-up deploy-mcp-down
.DEFAULT_GOAL := help
help:
	@echo "Available targets:"
	@echo "  build         - Build the dev container"
	@echo "  up            - Start app + Chroma (the production stack)"
	@echo "  up-dbs        - Also start Qdrant + pgvector (tests, comparisons)"
	@echo "  down          - Stop all services, including Qdrant and pgvector"
	@echo "  shell         - Open a shell in the dev container"
	@echo "  logs          - Follow service logs (usage: make logs [SERVICE=chroma])"
	@echo "  ps            - Show all services and their health"
	@echo "  clean         - Remove containers and dangling images (data volumes are kept)"
	@echo "  check-mount   - Verify the app container can see the repo (stale bind mount check)"
	@echo "  venv          - Set up the host Python virtualenv"
	@echo "  test          - Run the full test suite (needs Ollama for the live tests)"
	@echo "  test-fast     - Run the test suite without the live tests (no Ollama, no full-corpus indexing)"
	@echo "  check-ollama  - Verify Ollama connectivity"
	@echo "  check-chroma  - Verify Chroma connectivity"
	@echo "  check-qdrant  - Verify Qdrant connectivity"
	@echo "  check-pgvector - Verify pgvector connectivity"
	@echo "  measure-chunking - Run the chunking-strategy/batching measurement script"
	@echo "  smoke         - Health check of the local stack: index, LLM call, reranker, embedder, agents (needs make up)"
	@echo "  rag-demo      - Run the full load->chunk->embed->store->retrieve pipeline"
	@echo "  rag-query     - Ask a question (usage: make rag-query QUESTION=\"...\" [K=5] [DOC_TYPE=primary|meta] [MODE=vector|keyword|hybrid|all] [RERANK=true|false])"
	@echo "  agent-ask     - Ask the agent a question; it calls the search itself (usage: make agent-ask QUESTION=\"...\"; needs make up and the model in config.yml)"
	@echo "  multi-agent-ask - Ask the planner, retriever and executor (usage: make multi-agent-ask QUESTION=\"...\"; needs make up and the model in config.yml)"
	@echo "  multi-agent-mcp-ask - multi-agent-ask with the passages from the MCP server (usage: make multi-agent-mcp-ask QUESTION=\"...\"; first run make mcp-server MCP_TRANSPORT=streamable-http in another terminal)"
	@echo "  rag-eval      - Evaluate the pipeline on the golden set (usage: make rag-eval [ARGS=\"--compare\"] or [ARGS=\"--pipeline plain|agent|graph\"])"
	@echo "  compare-dbs   - Compare retrieval across all three vector DBs"
	@echo "  persistence-check - Prove the Chroma volume survives a container recreate"
	@echo "  reset-db      - Reset a vector DB (usage: make reset-db DB=chroma)"
	@echo "  oci-plan      - Preview OCI infrastructure changes"
	@echo "  oci-apply     - Apply OCI infrastructure changes"
	@echo "  oci-output    - Show OCI Terraform outputs"
	@echo "  oci-verify    - Run known-state verification checks against OCI infra"
	@echo "  compute-output - Show compute instance outputs (ID, public IP, shape)"
	@echo "  compute-ssh    - SSH into the capstone compute instance"
	@echo "  azure-plan    - Preview Azure infrastructure changes"
	@echo "  azure-apply   - Apply Azure infrastructure changes"
	@echo "  azure-output  - Show Azure Terraform outputs"
	@echo "  deploy-bootstrap - Install Docker, swap and the deploy directory on the OCI VM (safe to re-run)"
	@echo "  deploy-image  - Build the production image and send it to the VM (docker save | ssh | docker load)"
	@echo "  deploy-sync   - Copy docker-compose.prod.yml to the VM"
	@echo "  deploy-up     - Start Chroma on the VM (the production stack)"
	@echo "  deploy-mcp-up - Start the MCP server on the VM (127.0.0.1:3001, reach it through an SSH tunnel; also starts Chroma)"
	@echo "  deploy-mcp-down - Stop the MCP server on the VM (Chroma keeps running)"
	@echo "  deploy-index  - Index notes/ into Chroma on the VM (takes several minutes)"
	@echo "  deploy-cache-fill - Download both models into the hf-cache volume on the VM (needs internet; offline mode must be off)"
	@echo "  deploy-rag-query - Ask a question on the VM (usage: make deploy-rag-query QUESTION='...')"
	@echo "  deploy-agent-ask - Ask the agent on the VM (usage: make deploy-agent-ask QUESTION='...')"
	@echo "  deploy-multi-agent-ask - Ask the planner, retriever and executor on the VM (usage: make deploy-multi-agent-ask QUESTION='...')"
	@echo "  deploy-multi-agent-mcp-ask - deploy-multi-agent-ask with the passages from the MCP server (usage: make deploy-multi-agent-mcp-ask QUESTION='...'; needs make deploy-mcp-up)"
	@echo "  deploy-mcp-ask - Ask the running MCP server on the VM (usage: make deploy-mcp-ask QUESTION='...'; needs make deploy-mcp-up)"
	@echo "  deploy-status - Show VM containers, memory, swap and disk"
	@echo "  deploy-smoke  - Health check on the VM: Chroma, index, LLM call, agents, MCP server if started, memory"
	@echo "  deploy-down   - Stop the VM stack (volumes are kept)"
	@echo "  deploy-stack  - Bootstrap, send the image and start Chroma on a clean VM"
	@echo "                  deploy-* targets take VM_NAME=<name> (default: the first VM) or VM_IP=<ip>"
	@echo "  vm-launch     - Launch an extra OCI instance (usage: make vm-launch VM_NAME=<name> [VM_SHAPE=<shape>])"
	@echo "  vm-terminate  - Terminate an extra instance and delete its boot volume (usage: make vm-terminate VM_NAME=<name>)"
	@echo "  vm-ip         - Print the public IP of a running instance (usage: make vm-ip [VM_NAME=<name>])"
	@echo "  vm-env        - Manage .env on a VM (usage: make vm-env VM_ACTION=init|offline-on|offline-off|keys [VM_NAME=<name>])"
	@echo "  mcp-hello-server - Run the hello MCP server over HTTP on 127.0.0.1:3001 (host venv, Ctrl+C stops it)"
	@echo "  mcp-hello-client - Run the hello MCP client (usage: make mcp-hello-client [MCP_MODE=stdio|url]; url needs mcp-hello-server running)"
	@echo "  mcp-inspect   - Open the MCP Inspector (usage: make mcp-inspect [MCP_INSPECT_SERVER=hello|eai] [MCP_INSPECT_ARGS='...']; eai needs make up and takes Inspector options; needs Node 22.19+; loads nvm if node is not on PATH)"
	@echo "  mcp-server    - Run the EAI MCP server in the app container (usage: make mcp-server [MCP_TRANSPORT=stdio|streamable-http] [MCP_PORT=3001] [MCP_HOST=127.0.0.1] [MCP_OFFLINE=true] [FORCE=1]; MCP_OFFLINE=true adds --offline (models load from the cache only; refuses if a model folder is missing, FORCE=1 skips that check; run make hf-cache-fill first on a new machine); HTTP mode needs a terminal and Ctrl+C stops it; stdio and streamable-http are both tested; start-up took 17 to 47 s in recorded runs)"
	@echo "  hf-cache-fill - Download both models into the hf-cache volume (needs internet; the cache is shared by every Python process in the app container)"
	@echo "  mcp-ask       - Ask one question through the MCP server's tools (usage: make mcp-ask QUESTION=\"...\" [K=5] [DOC_TYPE=primary|meta] [MCP_COLLECTION=<name>] [SHOW_HITS=true] [MCP_URL=http://127.0.0.1:3001/mcp]; needs make up; starts its own server (about 30 s) unless MCP_URL names one that is already running, then the model call)"
	@echo "  mcp-resources - List the MCP server's resources, or read one (usage: make mcp-resources [RESOURCE_URI=eai://sources] [MCP_COLLECTION=<name>] [MCP_URL=http://127.0.0.1:3001/mcp]; needs make up; starts its own server (about 30 s) unless MCP_URL names one that is already running; no model call)"
	@echo "  mcp-end-to-end - Run the documented MCP client commands through their make targets, stdio then HTTP (usage: make mcp-end-to-end [MCP_E2E_ARGS=--skip-ask]; needs make up; starts and stops its own HTTP server in the app container; 218 s with the model calls in the one run recorded; --skip-ask skips them)"
build:
	docker compose build
up:
	docker compose up -d --build
up-dbs:
	docker compose --profile dbs up -d --wait
down:
	docker compose --profile dbs down
shell:
	docker compose exec app bash
logs:
	docker compose --profile dbs logs -f --tail=100 $(SERVICE)
ps:
	docker compose --profile dbs ps
clean:
	docker compose --profile dbs down --remove-orphans
	docker image prune -f
	@echo "Containers removed. Data volumes kept (use make reset-db DB=... to empty a database)."
check-mount:
	@docker compose exec -T app test -f /app/config.yml -a -f /app/src/eai/settings/__init__.py \
		&& echo "OK: the app container sees the repo at /app" \
		|| { echo "Error: the app container cannot see the repo (not running, or the bind mount is empty/stale)."; \
			echo "Fix: make up, or docker compose up -d --force-recreate --no-deps app"; exit 1; }
venv:
	./scripts/setup-venv.sh
test: up-dbs
	docker compose exec app pytest
test-fast: up-dbs
	docker compose exec app pytest -m "not live"
check-ollama:
	docker compose exec app python -m eai.scripts.check_ollama
check-chroma:
	docker compose exec app python -m eai.scripts.vector_db.check_chroma
check-qdrant: up-dbs
	docker compose exec app python -m eai.scripts.vector_db.check_qdrant
check-pgvector: up-dbs
	docker compose exec app python -m eai.scripts.vector_db.check_pgvector
smoke:
	@docker compose exec -T -e HF_HUB_DISABLE_PROGRESS_BARS=1 -e HF_HUB_VERBOSITY=error -e TRANSFORMERS_VERBOSITY=error \
		app python -m eai.scripts.smoke_checks </dev/null
measure-chunking:
	docker compose exec app python -m eai.scripts.measure_chunking_and_batching
rag-demo:
	docker compose exec app python -m eai.rag.ingestion
rag-query:
	@if [ -z "$(QUESTION)" ]; then \
		echo "Error: QUESTION not set. Usage: make rag-query QUESTION=\"your question\" [K=5] [DOC_TYPE=primary|meta] [MODE=vector|keyword|hybrid|all] [RERANK=true|false]"; \
		exit 1; \
	fi
	@docker compose exec -e HF_HUB_DISABLE_PROGRESS_BARS=1 -e HF_HUB_VERBOSITY=error -e TRANSFORMERS_VERBOSITY=error \
		app python -m eai.scripts.rag.rag_query --question "$(QUESTION)" \
		$(if $(K),--k $(K)) $(if $(DOC_TYPE),--doc-type $(DOC_TYPE)) \
		$(if $(MODE),--mode $(MODE)) \
		$(if $(RERANK),$(if $(filter true,$(RERANK)),--reranker,--no-reranker))
agent-ask:
	@if [ -z "$(QUESTION)" ]; then \
		echo "Error: QUESTION not set. Usage: make agent-ask QUESTION=\"your question\""; \
		exit 1; \
	fi
	@docker compose exec -e HF_HUB_DISABLE_PROGRESS_BARS=1 -e HF_HUB_VERBOSITY=error -e TRANSFORMERS_VERBOSITY=error \
		app python -m eai.scripts.agents.agent_ask --question "$(QUESTION)"
multi-agent-ask:
	@if [ -z "$(QUESTION)" ]; then \
		echo "Error: QUESTION not set. Usage: make multi-agent-ask QUESTION=\"your question\""; \
		exit 1; \
	fi
	@docker compose exec -e HF_HUB_DISABLE_PROGRESS_BARS=1 -e HF_HUB_VERBOSITY=error -e TRANSFORMERS_VERBOSITY=error \
		app python -m eai.scripts.agents.multi_agent_ask --question "$(QUESTION)"
multi-agent-mcp-ask:
	@if [ -z "$(QUESTION)" ]; then \
		echo "Error: QUESTION not set. Usage: make multi-agent-mcp-ask QUESTION=\"your question\""; \
		exit 1; \
	fi
	@docker compose exec -e HF_HUB_DISABLE_PROGRESS_BARS=1 -e HF_HUB_VERBOSITY=error -e TRANSFORMERS_VERBOSITY=error \
		app python -m eai.scripts.agents.multi_agent_ask --question "$(QUESTION)" --retrieval mcp
rag-eval:
	@docker compose exec -e HF_HUB_DISABLE_PROGRESS_BARS=1 -e HF_HUB_VERBOSITY=error -e TRANSFORMERS_VERBOSITY=error \
		app python -m eai.scripts.rag.rag_eval $(ARGS)
persistence-check: up
	docker compose exec app python -m eai.scripts.vector_db.check_persistence seed
	docker compose up -d --force-recreate --no-deps --wait chroma
	docker compose exec app python -m eai.scripts.vector_db.check_persistence verify
compare-dbs: up-dbs
	docker compose exec app python -m eai.scripts.vector_db.compare_vector_dbs
reset-db:
	@if [ -z "$(DB)" ]; then \
		echo "Error: DB not set. Usage: make reset-db DB=chroma (chroma|qdrant|pgvector)"; \
		exit 1; \
	fi
	docker compose exec app python -m eai.scripts.vector_db.reset_vector_db --db $(DB)
oci-plan:
	@if [ ! -f ~/.oci/config ]; then \
		echo "Error: ~/.oci/config not found. Run 'oci setup config' first."; \
		exit 1; \
	fi
	cd infra/oci && terraform plan
oci-apply:
	@if [ ! -f ~/.oci/config ]; then \
		echo "Error: ~/.oci/config not found. Run 'oci setup config' first."; \
		exit 1; \
	fi
	cd infra/oci && terraform apply
oci-output:
	cd infra/oci && terraform output
oci-verify:
	@./scripts/verify-oci-infra.sh
compute-output:
	@cd infra/oci && \
	echo "instance_id: $$(terraform output -raw instance_id)" && \
	echo "instance_display_name: $$(terraform output -raw instance_display_name)" && \
	echo "instance_public_ip: $$(terraform output -raw instance_public_ip)" && \
	echo "instance_shape: $$(terraform output -raw instance_shape)"
compute-ssh:
	ssh -i ~/.ssh/oci_capstone_compute ubuntu@$$(cd infra/oci && terraform output -raw instance_public_ip)
azure-plan:
	@if ! az account show > /dev/null 2>&1; then \
		echo "Error: not logged in to Azure CLI. Run 'az login' first."; \
		exit 1; \
    fi
	cd infra/azure && terraform plan
azure-apply:
	@if ! az account show > /dev/null 2>&1; then \
		echo "Error: not logged in to Azure CLI. Run 'az login' first."; \
		exit 1; \
	fi
	cd infra/azure && terraform apply
azure-output:
	cd infra/azure && terraform output

# ---- Production deployment to the OCI VM (Story 1.8.3) ----
# VM_IP defaults to the first VM (Terraform). Pick another VM with VM_NAME=<name>, or override with VM_IP=1.2.3.4
VM_USER ?= ubuntu
VM_KEY ?= $(HOME)/.ssh/oci_capstone_compute
VM_DIR ?= eai
ifneq ($(filter deploy-%,$(MAKECMDGOALS)),)
ifndef VM_IP
VM_IP := $(shell ./scripts/vm-ip.sh "$(VM_NAME)")
endif
endif
VM_HOST = $(VM_USER)@$(or $(VM_IP),$(error No VM IP found: pass VM_NAME=<name> or VM_IP=<ip>))
VM_SSH = ssh -i $(VM_KEY) -o IdentitiesOnly=yes -o ServerAliveInterval=30 $(VM_HOST)
VM_COMPOSE = cd $(VM_DIR) && docker compose -f docker-compose.prod.yml

deploy-bootstrap:
	$(VM_SSH) 'bash -s' < scripts/vm-bootstrap.sh

deploy-image: SHELL := /bin/bash
deploy-image:
	docker build --target production -t eai-app:prod .
	set -o pipefail; docker save eai-app:prod | gzip | $(VM_SSH) 'gunzip | docker load'
	$(VM_SSH) 'docker image prune -f'

deploy-sync:
	$(VM_SSH) 'mkdir -p $(VM_DIR)'
	scp -i $(VM_KEY) -o IdentitiesOnly=yes docker-compose.prod.yml $(VM_HOST):$(VM_DIR)/docker-compose.prod.yml

deploy-up: deploy-sync
	$(VM_SSH) '$(VM_COMPOSE) up -d --wait chroma'

deploy-mcp-up: deploy-sync
	$(VM_SSH) '$(VM_COMPOSE) up -d --wait mcp'

deploy-mcp-down:
	$(VM_SSH) '$(VM_COMPOSE) stop mcp'

deploy-index:
	$(VM_SSH) '$(VM_COMPOSE) --profile cli run --rm -T app python -m eai.rag.ingestion'

# Downloads both models into the hf-cache volume on the VM (needs internet; HF_HUB_OFFLINE must be
# unset, so run it before `make vm-env VM_ACTION=offline-on`). It runs the same module as
# hf-cache-fill, which reads the model names from config.yml, so the image on the VM must be
# built after eai.scripts.fill_model_cache was added (make deploy-image).
deploy-cache-fill:
	$(VM_SSH) '$(VM_COMPOSE) --profile cli run --rm -T app python -m eai.scripts.fill_model_cache'

deploy-rag-query:
	@if [ -z "$(QUESTION)" ]; then echo 'Error: QUESTION not set. Usage: make deploy-rag-query QUESTION="your question" (no quotes inside the question)'; exit 1; fi
	$(VM_SSH) '$(VM_COMPOSE) --profile cli run --rm -T app python -m eai.scripts.rag.rag_query --question "$(QUESTION)"'

deploy-agent-ask:
	@if [ -z "$(QUESTION)" ]; then echo 'Error: QUESTION not set. Usage: make deploy-agent-ask QUESTION="your question" (no quotes inside the question)'; exit 1; fi
	$(VM_SSH) '$(VM_COMPOSE) --profile cli run --rm -T app python -m eai.scripts.agents.agent_ask --question "$(QUESTION)"'

deploy-multi-agent-ask:
	@if [ -z "$(QUESTION)" ]; then echo 'Error: QUESTION not set. Usage: make deploy-multi-agent-ask QUESTION="your question" (no quotes inside the question)'; exit 1; fi
	$(VM_SSH) '$(VM_COMPOSE) --profile cli run --rm -T app python -m eai.scripts.agents.multi_agent_ask --question "$(QUESTION)"'

deploy-multi-agent-mcp-ask:
	@if [ -z "$(QUESTION)" ]; then echo 'Error: QUESTION not set. Usage: make deploy-multi-agent-mcp-ask QUESTION="your question" (no quotes inside the question)'; exit 1; fi
	$(VM_SSH) '$(VM_COMPOSE) --profile cli run --rm -T mcp-client python -m eai.scripts.agents.multi_agent_ask --question "$(QUESTION)" --retrieval mcp'

# Runs the client inside the running mcp container, so no tunnel is needed.
deploy-mcp-ask:
	@if [ -z "$(QUESTION)" ]; then echo 'Error: QUESTION not set. Usage: make deploy-mcp-ask QUESTION="your question" (no quotes inside the question)'; exit 1; fi
	$(VM_SSH) '$(VM_COMPOSE) exec -T mcp python -m eai.mcp.client --question "$(QUESTION)" --url http://127.0.0.1:3001/mcp'

deploy-status:
	$(VM_SSH) '($(VM_COMPOSE) ps); docker stats --no-stream; ($(VM_COMPOSE) exec -T mcp sh -c "cd /sys/fs/cgroup && grep . memory.current memory.peak memory.swap.current memory.events") || echo "mcp cgroup memory not read"; free -m; swapon --show; df -h /'

deploy-smoke:
	$(VM_SSH) 'bash -s' < scripts/vm-smoke.sh

deploy-down:
	$(VM_SSH) '$(VM_COMPOSE) down'

deploy-stack: deploy-bootstrap deploy-image deploy-up

# Launch / terminate an extra OCI instance (name required). The first VM is Terraform-managed.
vm-launch:
	@test -n "$(VM_NAME)" || { echo "Usage: make vm-launch VM_NAME=<name> [VM_SHAPE=<shape>]" >&2; exit 2; }
	./scripts/launch-oci-instance.sh "$(VM_NAME)" $(VM_SHAPE)

vm-terminate:
	@test -n "$(VM_NAME)" || { echo "Usage: make vm-terminate VM_NAME=<name>" >&2; exit 2; }
	./scripts/terminate-oci-instance.sh "$(VM_NAME)"

# Print a VM's public IP (first VM by default).
vm-ip:
	@./scripts/vm-ip.sh "$(VM_NAME)"

# Manage ~/eai/.env on a VM (secrets never shown). See scripts/vm-env.sh.
vm-env:
	@test -n "$(VM_ACTION)" || { echo "Usage: make vm-env VM_ACTION=init|offline-on|offline-off|keys [VM_NAME=<name>]" >&2; exit 2; }
	./scripts/vm-env.sh "$(VM_ACTION)" $(VM_NAME)

# Hello MCP server over Streamable HTTP on 127.0.0.1:3001 (host venv, Ctrl+C stops it).
# Port 3001 because 8000 (app) and 8001 (Chroma) are in use.
mcp-hello-server:
	@python -c 'import mcp' 2>/dev/null || { echo "Error: the mcp package is not importable. Activate the host venv first (make venv)." >&2; exit 2; }
	python -m labs.mcp.hello.server --transport streamable-http --port 3001

# Hello MCP client. stdio starts its own server; url needs make mcp-hello-server running.
mcp-hello-client:
	@python -c 'import mcp' 2>/dev/null || { echo "Error: the mcp package is not importable. Activate the host venv first (make venv)." >&2; exit 2; }
	python -m labs.mcp.hello.client --mode $(or $(MCP_MODE),stdio)

# MCP Inspector (web UI). hello (default) runs labs/mcp/hello/server.py in the host venv; eai runs the real server in the app container (needs `make up`).
# MCP_INSPECT_ARGS go to the Inspector before the server command. It prints a session URL with a token: do not share it.
mcp-inspect:
	./scripts/mcp-inspect.sh $(or $(MCP_INSPECT_SERVER),hello) $(MCP_INSPECT_ARGS)

# EAI MCP server in the app container (needs `make up`). The recipe is silent (@) because
# over stdio any extra line on stdout would corrupt the protocol; logs go to stderr.
# streamable-http is tested inside the container. docker-compose.yml publishes 127.0.0.1:3001 for the app
# container (the host side is loopback only). A server bound to 127.0.0.1 inside the container got no
# reply from the host in the 2.3.2 lab, so use MCP_HOST=0.0.0.0 to reach it from the host.
# Since 2.6.3 the server passes its own Host and Origin check (loopback names only) for every
# bind address: with MCP_HOST=0.0.0.0 a request with another Host gets 421 and another Origin
# 403 (tests/mcp/server/test_host_check.py). One ask runs at a time and is cut off
# after --ask-time-limit SECONDS on the server command line (default 240).
# HTTP mode runs without -T so that Ctrl+C reaches the server: with -T it kept running after
# Ctrl+C in two runs (2.3.4, cause not observed). stdio keeps -T so stdout carries only the
# protocol. Without -T the command needs a terminal.
mcp-server:
	@$(if $(filter true,$(MCP_OFFLINE)),$(if $(filter 1,$(FORCE)),,docker compose exec -T app python -m eai.scripts.fill_model_cache --check </dev/null || { echo "Run make hf-cache-fill first (needs internet) or set FORCE=1 to skip this check." >&2; exit 1; }))
	@docker compose exec $(if $(filter streamable-http,$(MCP_TRANSPORT)),,-T) app python -m eai.mcp.server --transport $(or $(MCP_TRANSPORT),stdio) --port $(or $(MCP_PORT),3001) $(if $(MCP_HOST),--host $(MCP_HOST)) $(if $(filter true,$(MCP_OFFLINE)),--offline)

# Downloads both models into the hf-cache volume (needs internet). The volume is shared by
# every Python process in the app container, not only the MCP server. The names come from
# config.yml (eai.scripts.fill_model_cache). It loads
# each model, so a model that cannot be loaded stops it with an error.
hf-cache-fill:
	@docker compose exec -T app python -m eai.scripts.fill_model_cache </dev/null

# One question through the MCP server's tools (needs `make up`). Each run starts its own
# server (about 30 s), and ask calls the model. MCP_COLLECTION points the server at another
# Chroma collection (EAI_MCP_COLLECTION). The result goes to stdout, errors to stderr.
# MCP_URL connects to a server that is already running (streamable HTTP) instead of starting
# one, and MCP_COLLECTION then has no effect (that server chose its collection). The command
# runs inside the app container, so 127.0.0.1 there is the container's own loopback.
mcp-ask:
	@if [ -z "$(QUESTION)" ]; then \
		echo "Error: QUESTION not set. Usage: make mcp-ask QUESTION=\"your question\" [K=5] [DOC_TYPE=primary|meta] [MCP_COLLECTION=<name>] [SHOW_HITS=true] [MCP_URL=http://127.0.0.1:3001/mcp]"; \
		exit 1; \
	fi
	@docker compose exec -T $(if $(MCP_COLLECTION),-e EAI_MCP_COLLECTION=$(MCP_COLLECTION)) \
		app python -m eai.mcp.client --question "$(QUESTION)" \
		$(if $(K),--k $(K)) $(if $(DOC_TYPE),--doc-type $(DOC_TYPE)) \
		$(if $(filter true,$(SHOW_HITS)),--show-hits) \
		$(if $(MCP_URL),--url $(MCP_URL))

# mcp-resources lists the resource URIs and URI templates, or with RESOURCE_URI prints the
# text the server returns for that URI (2.4.3). MCP_URL and MCP_COLLECTION work as in mcp-ask.
mcp-resources:
	@docker compose exec -T $(if $(MCP_COLLECTION),-e EAI_MCP_COLLECTION=$(MCP_COLLECTION)) \
		app python -m eai.mcp.client \
		$(if $(RESOURCE_URI),--read-resource "$(RESOURCE_URI)",--list-resources) \
		$(if $(MCP_URL),--url $(MCP_URL))

# End-to-end check of the MCP client commands in README order (2.4.3). Not part of CI.
# MCP_E2E_ARGS=--skip-ask skips the two runs that call the model.
mcp-end-to-end:
	./scripts/mcp-end-to-end.sh $(MCP_E2E_ARGS)
