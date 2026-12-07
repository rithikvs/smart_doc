#!/bin/bash
echo "Starting Aazhi AI Backend (Firebase + Gemini)..."
python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1
