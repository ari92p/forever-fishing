#!/bin/zsh
cd "${0:A:h}"
if [[ -x .venv312/bin/python ]]; then
  .venv312/bin/python -u scripts/poc-fish.py --cycles 5
else
  .venv/bin/python -u scripts/poc-fish.py --cycles 5
fi
