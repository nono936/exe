@echo off
title Build Minecraft Clone EXE
echo ---------------------------------------
echo   Building EXE with PyInstaller...
echo ---------------------------------------
echo.

REM 切換到這個 bat 所在目錄
cd /d "%~dp0"

REM 打包（保留 console）
pyinstaller minecraft_clone_zhui_v19.py ^
 --add-data "assets;assets" ^
 --add-data "saves;saves" ^
 --noconfirm

echo.
echo ---------------------------------------
echo   Build finished!
echo   EXE Output:
echo   dist\minecraft_clone_zhui_v19\minecraft_clone_zhui_v19.exe
echo ---------------------------------------
pause
