#!/bin/bash
# ─────────────────────────────────────────────────────────────────────
# init-ssl.sh — Obtain the initial Let's Encrypt certificate for
#               whatsappwebhook.ddns.net before starting the full stack.
#
# Run once on the server:
#   bash deployment/ssl/init-ssl.sh your-email@example.com
#
# Requires: Docker, ports 80 open, DDNS A-record already pointing to
#           this server's public IP.
# ─────────────────────────────────────────────────────────────────────

set -euo pipefail

DOMAIN="whatsappwebhook.ddns.net"
EMAIL="${1:-}"

if [[ -z "$EMAIL" ]]; then
  echo "Usage: $0 <your-email>"
  exit 1
fi

echo ">>> Obtaining TLS certificate for $DOMAIN ..."

# Bring up only nginx (HTTP mode) so certbot can complete the ACME challenge.
# The nginx config already serves /.well-known/acme-challenge/ on port 80.
docker compose -f docker-compose.prod.yml up -d nginx

sleep 3

docker compose -f docker-compose.prod.yml run --rm certbot certonly \
  --webroot \
  --webroot-path /var/www/certbot \
  --email "$EMAIL" \
  --agree-tos \
  --no-eff-email \
  -d "$DOMAIN"

echo ">>> Certificate obtained. Reloading nginx ..."
docker compose -f docker-compose.prod.yml exec nginx nginx -s reload

echo ""
echo "✓ SSL ready. Now start the full stack:"
echo "  docker compose -f docker-compose.prod.yml up -d"
