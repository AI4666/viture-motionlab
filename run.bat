@echo off
"%LOCALAPPDATA%\Programs\Python\Python312\python.exe" main.py
if %ERRORLEVEL% NEQ 0 (
    python main.py
)
