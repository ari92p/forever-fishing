#!/bin/zsh
cd "${0:A:h}"
if [[ ! -x .venv/bin/python ]]; then
  python3 -m venv .venv || exit 1
fi
if [[ ! -e .venv/fishing-mac-ready ]]; then
  .venv/bin/python -m pip install -r requirements-mac.txt || exit 1
  touch .venv/fishing-mac-ready
fi
.venv/bin/python run.py
