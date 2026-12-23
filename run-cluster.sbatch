#!/bin/bash
#SBATCH --job-name=mk-kg-v3
#SBATCH --partition=openlab-queue
#SBATCH --gres=gpu:standard:1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=16G
#SBATCH --time=20:00:00
#SBATCH --output=kg-%j.log

set -euo pipefail
cd "$SLURM_SUBMIT_DIR"

export PATH="$HOME/mk-claims-pilot/ollama/bin:$PATH"
export OLLAMA_MODELS="$HOME/mk-claims-pilot/models"
export OLLAMA_HOST="127.0.0.1:$((20000 + SLURM_JOB_ID % 20000))"
export NO_PROXY=127.0.0.1,localhost
export no_proxy=$NO_PROXY

nvidia-smi
.venv/bin/python -u run-cluster.py "${1:-data/development-iteration.json}"
