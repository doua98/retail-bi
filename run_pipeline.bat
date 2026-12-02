@echo off
cd /d "%~dp0"
uv run python src\pipeline.py
exit /b %ERRORLEVEL%