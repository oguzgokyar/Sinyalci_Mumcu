#!/bin/bash
cd /opt/data/Sinyalci_Mumcu
export PYTHONPATH=.

while true; do
    echo "[$(date -u)] Starting Sinyalci_Mumcu server on port 8000..."
    /opt/data/Sinyalci_Mumcu/.venv/bin/python -m uvicorn src.api.main:app --host 0.0.0.0 --port 8000
    EXIT_CODE=$?
    echo "[$(date -u)] Sinyalci_Mumcu server exited with code $EXIT_CODE. Restarting in 3 seconds..."
    sleep 3
done
