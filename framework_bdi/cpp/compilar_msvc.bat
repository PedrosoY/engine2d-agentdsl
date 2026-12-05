@echo off
rem Compila sem CMake, com o compilador do Visual Studio.
rem Rode no "Developer Command Prompt for VS" (ou depois de chamar vcvars64.bat).
rem Os exemplos acham os .asl em ..\agentes (rode-os de dentro da pasta cpp).
cd /d "%~dp0"
if not exist build mkdir build
cl /nologo /std:c++17 /EHsc /utf-8 /W4 /Iinclude src\*.cpp exemplos\sorveteria.cpp /Fobuild\ /Febuild\sorveteria.exe || exit /b 1
cl /nologo /std:c++17 /EHsc /utf-8 /W4 /Iinclude src\*.cpp exemplos\robo_limpeza.cpp /Fobuild\ /Febuild\robo_limpeza.exe || exit /b 1
cl /nologo /std:c++17 /EHsc /utf-8 /W4 /Iinclude src\*.cpp exemplos\robocup.cpp ws2_32.lib /Fobuild\ /Febuild\robocup.exe || exit /b 1
cl /nologo /std:c++17 /EHsc /utf-8 /W4 /Iinclude src\*.cpp testes\testes.cpp /Fobuild\ /Febuild\testes.exe || exit /b 1
echo.
echo Pronto: build\sorveteria.exe, build\robo_limpeza.exe, build\robocup.exe e build\testes.exe
