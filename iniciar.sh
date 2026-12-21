#!/usr/bin/env bash
# Portaria & Receção — arranque em Linux (cria o ambiente na primeira vez)
set -e
cd "$(dirname "$0")"

if [ ! -x ".venv/bin/python" ]; then
  echo "A criar o ambiente Python pela primeira vez..."
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r requirements.txt
fi

if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "Foi criado o ficheiro .env — edite-o para configurar o e-mail e o PIN."
fi

exec .venv/bin/python run.py
