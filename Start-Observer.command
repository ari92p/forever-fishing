#!/bin/zsh
cd "${0:A:h}"
if [[ -x .venv312/bin/python ]]; then
  .venv312/bin/python run.py --observe
else
  .venv/bin/python run.py --observe
fi
