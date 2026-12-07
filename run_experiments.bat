@echo off
REM NetDoctor - runs today's experiments. Double-click this file.
REM The API key, URL and model are read from Windows user environment variables (set once, see README).
cd /d "%~dp0"

if "%LLM_API_KEY%"=="" (
    echo LLM_API_KEY is not set. Run the one-time setup command from README.md first,
    echo then close this window and double-click this file again.
    pause
    exit /b 1
)
if "%LLM_BASE_URL%"=="" set LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
if "%LLM_MODEL%"=="" set LLM_MODEL=gemini-3.5-flash-lite

echo Model: %LLM_MODEL%
echo.
echo === 1/2: hard set, all 5 prompt variants ===
python evaluate.py --set hard --runs 1 --delay 15
echo.
echo === 2/2: basic set, refined_v2 ===
python evaluate.py --set basic --variants refined_v2 --runs 1 --delay 15
echo.
echo Done. Results are in the "results" folder.
pause
