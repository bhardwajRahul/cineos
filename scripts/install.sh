#!/usr/bin/env bash
set -euo pipefail
sudo apt-get update
sudo apt-get install -y ffmpeg jq python3-venv
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
if [[ "${INSTALL_YOUTUBE:-0}" == "1" ]]; then
  pip install -r requirements-youtube.txt
fi
cp -n .env.example .env || true
echo "Install complete. Edit .env, verify ComfyUI, then run: source .venv/bin/activate && python run.py"
