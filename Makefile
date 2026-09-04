.PHONY: help up down shell venv check-ollama check-chroma check-qdrant check-pgvector test oci-plan oci-apply oci-output oci-verify compute-output compute-ssh azure-plan azure-apply azure-output
.DEFAULT_GOAL := help
help:
	@echo "Available targets:"
	@echo "  up            - Start the dev container"
	@echo "  down          - Stop the dev container"
	@echo "  shell         - Open a shell in the dev container"
	@echo "  test          - Run the test suite"
	@echo "  check-ollama  - Verify Ollama connectivity"
	@echo "  check-chroma  - Verify Chroma connectivity"
	@echo "  check-qdrant  - Verify Qdrant connectivity"
	@echo "  check-pgvector - Verify pgvector connectivity"
	@echo "  oci-plan      - Preview OCI infrastructure changes"
	@echo "  oci-apply     - Apply OCI infrastructure changes"
	@echo "  oci-output    - Show OCI Terraform outputs"
	@echo "  oci-verify    - Run known-state verification checks against OCI infra"
	@echo "  compute-output - Show compute instance outputs (ID, public IP, shape)"
	@echo "  compute-ssh    - SSH into the capstone compute instance"
	@echo "  azure-plan    - Preview Azure infrastructure changes"
	@echo "  azure-apply   - Apply Azure infrastructure changes"
	@echo "  azure-output  - Show Azure Terraform outputs"
up:
	docker compose up -d --build
down:
	docker compose down
shell:
	docker compose exec app bash
venv:
	./scripts/setup-venv.sh
check-ollama:
	docker compose exec app python scripts/check_ollama.py
check-chroma:
	docker compose exec app python scripts/check_chroma.py
check-qdrant:
	docker compose exec app python scripts/check_qdrant.py
check-pgvector:
	docker compose exec app python scripts/check_pgvector.py
test:
	docker compose exec app pytest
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