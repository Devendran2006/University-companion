@echo off
cd /d "%~dp0"
if not exist "venv\Scripts\activate.bat" (
  echo Virtual environment not found. Create it with: python -m venv venv
  pause
  exit /b 1
)
call "venv\Scripts\activate.bat"
python -m pip install -r requirements.txt
python -m uvicorn web_app:app --host 127.0.0.1 --port 8000 --reload
pause
