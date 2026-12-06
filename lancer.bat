@echo off
REM Lance le carnet de rando sur http://localhost:8734
cd /d "%~dp0"
start "" http://localhost:8734
python -m http.server 8734
