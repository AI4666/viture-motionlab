$pythonPath = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
if (Test-Path $pythonPath) {
    & $pythonPath main.py
} else {
    python main.py
}
