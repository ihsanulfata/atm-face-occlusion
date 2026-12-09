@echo off
setlocal
rem Siapkan lingkungan Windows: membuat .venv dan memasang semua paket. Cukup sekali, klik dua kali.
cd /d "%~dp0"
echo === Setup Monitor ATM ===

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY goto :nopython
%PY% --version >nul 2>nul
if errorlevel 1 goto :nopython

%PY% -c "import sys; sys.exit(0 if (3,10)<=sys.version_info[:2]<=(3,13) else 1)" >nul 2>nul
if errorlevel 1 echo [peringatan] Versi Python ini belum diuji. Disarankan Python 3.10 sampai 3.13.

if exist ".venv\Scripts\python.exe" goto :install
echo Membuat lingkungan .venv ...
%PY% -m venv .venv
if errorlevel 1 goto :gagalvenv

:install
echo Memasang paket, ini butuh beberapa menit ...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :gagalpip

echo.
echo Selesai. Jalankan aplikasi dengan klik dua kali jalankan.bat
echo Catatan: saat pertama kali dijalankan, model diunduh otomatis, jadi perlu internet.
pause
exit /b 0

:nopython
echo Python belum terpasang atau belum bisa dipakai.
echo Unduh dari https://www.python.org/downloads/ lalu centang "Add python.exe to PATH" saat instalasi.
pause
exit /b 1

:gagalvenv
echo Gagal membuat .venv.
pause
exit /b 1

:gagalpip
echo Gagal memasang paket. Periksa koneksi internet lalu jalankan setup.bat lagi.
echo Sistem yang didukung: Windows 64-bit. Windows ARM belum didukung oleh mediapipe.
pause
exit /b 1
