@echo off
cd /d "%~dp0"
if exist "%USERPROFILE%\AppData\Local\Programs\MetadataStudio\ffmpeg-9.1-essentials_build\bin\ffmpeg.exe" set "PATH=%USERPROFILE%\AppData\Local\Programs\MetadataStudio\ffmpeg-9.1-essentials_build\bin;%PATH%"
where py >nul 2>nul
if %errorlevel% equ 0 (
  py -3 app.py --port 8766
) else (
  python app.py --port 8766
)
if errorlevel 1 echo Install Python 3.10+ or check that port 8766 is free.
pause
