#!/usr/bin/env bash
# One-time setup of the Oracle Cloud Always Free VM (Ubuntu 24.04 aarch64, VM.Standard.A1.Flex,
# 2 OCPU / 12 GB). Run on the VM as the default "ubuntu" user:
#   curl -fsSL https://raw.githubusercontent.com/faresfadly1/ScholarAI/generative-ai-final-project/infra/oracle/bootstrap.sh | bash
# Installs Docker from Ubuntu's archive, opens 80/443 in the host firewall (Oracle's Ubuntu images
# REJECT everything except SSH by default), clones the repository, prepares the model directory and
# an hourly readiness ping that also keeps the free database from pausing. Idempotent.
set -euo pipefail
BRANCH="${SCHOLARAI_BRANCH:-generative-ai-final-project}"
REPO="${SCHOLARAI_REPO:-https://github.com/faresfadly1/ScholarAI.git}"
[[ "$(uname -m)" == "aarch64" ]] || echo "warning: expected aarch64 (Ampere A1)" >&2

sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io docker-compose-v2 git \
  iptables-persistent unattended-upgrades curl
sudo usermod -aG docker "$USER"
sudo systemctl enable --now docker

for port in 80 443; do
  sudo iptables -C INPUT -p tcp --dport "$port" -m state --state NEW -j ACCEPT 2>/dev/null \
    || sudo iptables -I INPUT 5 -p tcp --dport "$port" -m state --state NEW -j ACCEPT
done
sudo netfilter-persistent save

sudo mkdir -p /opt/scholarai/models && sudo chown "$USER" /opt/scholarai /opt/scholarai/models
if [[ ! -d /opt/scholarai/app/.git ]]; then
  git clone --branch "$BRANCH" "$REPO" /opt/scholarai/app
else
  git -C /opt/scholarai/app fetch origin "$BRANCH" && git -C /opt/scholarai/app checkout "$BRANCH" \
    && git -C /opt/scholarai/app pull --ff-only
fi

# Hourly readiness check from inside the API container (touches PostgreSQL; logs failures).
cat <<'CRON' | sudo tee /etc/cron.d/scholarai-ready >/dev/null
17 * * * * ubuntu cd /opt/scholarai/app/infra/oracle && docker compose --env-file vm.env exec -T api curl -fsS http://127.0.0.1:8000/ready >/dev/null 2>&1 || logger -t scholarai "ready check failed"
CRON

echo
echo "Done. Log out and back in (docker group), then:"
echo "  1. copy the two GGUF files to /opt/scholarai/models (see the runbook)"
echo "  2. cp /opt/scholarai/app/infra/oracle/vm.env.example /opt/scholarai/app/infra/oracle/vm.env && chmod 600 it, fill it in"
echo "  3. cd /opt/scholarai/app/infra/oracle && docker compose --env-file vm.env --profile staging up -d --build"
