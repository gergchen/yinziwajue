@echo off
echo Starting AStock Alpha Engine...
cd /d d:\claude\yinziwajue

echo [1/3] Starting Backend (run_all.py)...
start "Backend" /min C:\Python314\python.exe run_all.py

timeout /t 5 /nobreak >nul

echo [2/3] Starting Frontend (Dashboard)...
start "Frontend" C:\Python314\python.exe -m streamlit run dashboard.py --server.port 8501 --server.headless true

timeout /t 10 /nobreak >nul

echo [3/3] Opening Browser...
start "Browser" C:\Python314\python.exe open_browser.py

echo Done. Access at http://localhost:8501
