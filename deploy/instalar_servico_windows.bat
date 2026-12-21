@echo off
REM Instala a Portaria como servico do Windows usando o NSSM (https://nssm.cc)
REM Executar como Administrador, com o nssm.exe nesta pasta ou no PATH.
chcp 65001 >nul
cd /d "%~dp0\.."
set PASTA=%CD%

if not exist ".venv\Scripts\python.exe" (
    echo Execute primeiro o iniciar.bat uma vez para criar o ambiente.
    pause & exit /b 1
)

where nssm >nul 2>nul
if errorlevel 1 (
    if exist "%~dp0nssm.exe" ( set NSSM="%~dp0nssm.exe" ) else ( echo nssm.exe nao encontrado. & pause & exit /b 1 )
) else ( set NSSM=nssm )

%NSSM% install Portaria "%PASTA%\.venv\Scripts\python.exe" "%PASTA%\run.py"
%NSSM% set Portaria AppDirectory "%PASTA%"
%NSSM% set Portaria DisplayName "Portaria e Rececao"
%NSSM% set Portaria Start SERVICE_AUTO_START
%NSSM% set Portaria AppStdout "%PASTA%\data\servico.log"
%NSSM% set Portaria AppStderr "%PASTA%\data\servico.log"
%NSSM% set Portaria AppRotateFiles 1
%NSSM% set Portaria AppRotateBytes 5000000

REM Abre a porta na firewall do Windows (rede privada/dominio)
for /f "tokens=2 delims==" %%p in ('findstr /b "PORT=" .env 2^>nul') do set PORTA=%%p
if "%PORTA%"=="" set PORTA=8080
netsh advfirewall firewall add rule name="Portaria %PORTA%" dir=in action=allow protocol=TCP localport=%PORTA% profile=private,domain

%NSSM% start Portaria
echo.
echo Servico instalado e iniciado. Aceda em http://localhost:%PORTA%
pause
