#!/usr/bin/env bash
# Build script para Render.com
# Configurar este script como Build Command no dashboard do Render:
#   ./build.sh
# Ou pelo render.yaml (blueprint).
set -euo pipefail

echo "==> pip install"
pip install --upgrade pip
pip install -r requirements.txt

echo "==> Instalando Chromium do Playwright (necessário para revista PDF on-demand)"
python -m playwright install --with-deps chromium

echo "==> Build concluído"
