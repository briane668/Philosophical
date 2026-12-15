@echo off
echo Starting Philosophy RAG backend...
cd /d "%~dp0"
py -3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
pause
