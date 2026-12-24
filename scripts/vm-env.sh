#!/usr/bin/env bash
# scripts/vm-env.sh
# Manage ~/eai/.env on a VM without secrets on screen, in shell history or in chat.
# Usage: scripts/vm-env.sh <init|offline-on|offline-off|keys> [vm-name]
#   init         create .env from hidden prompts (refuses if it exists)
#   offline-on   add HF_HUB_OFFLINE=1 (refuses unless both models are cached; FORCE=1 skips)
#   offline-off  remove HF_HUB_OFFLINE
#   keys         print key names only
# No vm-name = the Terraform-managed first VM.

set -uo pipefail

ACTION="${1:-}"
NAME="${2:-}"
VM_USER="${VM_USER:-ubuntu}"
VM_KEY="${VM_KEY:-$HOME/.ssh/oci_capstone_compute}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
case "$ACTION" in
  init|offline-on|offline-off|keys) ;;
  *) echo "Usage: $0 <init|offline-on|offline-off|keys> [vm-name]" >&2; exit 2 ;;
esac

IP="$("$ROOT/scripts/vm-ip.sh" "$NAME")" || exit 1
[ -n "$IP" ] || { echo "No VM IP found." >&2; exit 1; }
HOST="$VM_USER@$IP"
vm() { ssh -i "$VM_KEY" -o IdentitiesOnly=yes -o LogLevel=ERROR "$@"; }

case "$ACTION" in
  init)
    vm -t "$HOST" 'set -e; test ! -e ~/eai/.env || { echo ".env already exists; refusing"; exit 1; }; read -r -s -p "Cloudflare account ID (hidden): " A; echo; read -r -s -p "Cloudflare API token (hidden): " T; echo; umask 077; printf "CLOUDFLARE_ACCOUNT_ID=%s\nCLOUDFLARE_API_TOKEN=%s\nEAI_LLM_PROVIDER=cloudflare\nEAI_LLM_MODEL_NAME=@cf/ibm-granite/granite-4.0-h-micro\n" "$A" "$T" > ~/eai/.env; ls -l ~/eai/.env; wc -l ~/eai/.env'
    ;;
  keys)
    vm "$HOST" 'cut -d= -f1 ~/eai/.env'
    ;;
  offline-off)
    vm "$HOST" 'sed -i "/^HF_HUB_OFFLINE=/d" ~/eai/.env && echo "offline off"'
    ;;
  offline-on)
    if [ "${FORCE:-0}" != "1" ]; then
      # the check reads the model names from config.yml inside the image, so the image must be current
      vm "$HOST" 'cd eai && docker compose -f docker-compose.prod.yml --profile cli run --rm --no-deps -T app python -m eai.scripts.fill_model_cache --check < /dev/null' \
        || { echo "Refusing offline-on: run make deploy-cache-fill first (and make deploy-image if the image is old). FORCE=1 overrides." >&2; exit 1; }
    fi
    vm "$HOST" 'if grep -q "^HF_HUB_OFFLINE=" ~/eai/.env; then echo "already on"; else printf "HF_HUB_OFFLINE=1\n" >> ~/eai/.env && echo "offline on"; fi'
    ;;
esac
