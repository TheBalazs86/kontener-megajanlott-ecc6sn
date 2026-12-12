#!/usr/bin/env bash
set -euo pipefail

RELEASE_NAME="webapp"
CHART_DIR="./helm/webapp"
NAMESPACE="ecc6sn"

if ! command -v helm &> /dev/null; then
    echo "Hiba: A Helm nincs telepítve!"
    exit 1
fi

if helm status "$RELEASE_NAME" -n "$NAMESPACE" &> /dev/null; then
    echo "A '$RELEASE_NAME' release már létezik -> frissítés (upgrade)..."
else
    echo "A '$RELEASE_NAME' release még nem létezik -> telepítés (install)..."
fi

helm upgrade --install "$RELEASE_NAME" "$CHART_DIR" --namespace "$NAMESPACE" --create-namespace

echo ""
echo "=== Helm Release Status ==="
helm status "$RELEASE_NAME" -n "$NAMESPACE"
