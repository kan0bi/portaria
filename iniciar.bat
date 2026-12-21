@echo off
REM Portaria & Recepcao - arranque em Windows (cria o ambiente na primeira vez)
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo A criar o ambiente Python pela primeira vez...
    python -m venv .venv || (echo ERRO: Python nao encontrado. Instale o Python 3.10+ e marque "Add to PATH". & pause & exit /b 1)
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || (echo ERRO ao instalar dependencias. & pause & exit /b 1)
)

if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo Foi criado o ficheiro .env - edite-o para configurar o e-mail e o PIN.
)

".venv\Scripts\python.exe" run.py
pause
