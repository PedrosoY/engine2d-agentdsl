@echo off
rem Abre uma partida do RoboCup 2D (Capivaras x Rivais) no Ubuntu do WSL.
rem Uso: RoboCup.bat [jogadores_por_time] [c++]       ex.: RoboCup.bat 3
rem Antes, uma vez: instalar.sh (veja framework_bdi\robocup\README.md).
pushd "%~dp0"
wsl -d Ubuntu -u root bash partida.sh %1 %2
popd
