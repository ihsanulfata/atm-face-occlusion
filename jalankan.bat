@echo off
rem Klik dua kali untuk menjalankan worker deteksi + dashboard sekaligus.
rem Opsi tambahan diteruskan, contoh:  jalankan.bat --cam 1 --no-sound --kepekaan seimbang
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo .venv belum ada. Jalankan setup.bat dulu, cukup sekali.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" scripts\run_all.py %*
echo.
pause
