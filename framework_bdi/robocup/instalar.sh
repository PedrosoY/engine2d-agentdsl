#!/bin/bash
# Baixa, ajusta e compila o servidor (rcssserver) e o monitor (rcssmonitor) do
# RoboCup Soccer Simulation 2D, e o jogador em C++ do framework BDI.
#
# Rodar no Linux (Ubuntu) ou no Ubuntu do WSL, como root:
#     sudo bash instalar.sh [pasta]
# Pelo Windows (WSL), sem precisar da senha do Linux:
#     wsl -d Ubuntu -u root bash /mnt/c/.../framework_bdi/robocup/instalar.sh
#
# [pasta] é onde o servidor e o monitor ficam (padrão: /mnt/c/robocup, que é o C:\robocup do Windows;
# num Linux sem Windows, use por exemplo ~/robocup). Pode rodar de novo quantas vezes quiser:
# o que já foi baixado ou compilado é aproveitado.
set -e
PASTA=${1:-/mnt/c/robocup}
AQUI="$(cd "$(dirname "$0")" && pwd)"                 # framework_bdi/robocup
FRAMEWORK_CPP="$(cd "$AQUI/../cpp" && pwd)"           # framework_bdi/cpp
mkdir -p "$PASTA"
cd "$PASTA"

echo "=== 1/5 pacotes (compilador, CMake, flex, bison, Boost, Qt5, git) ==="
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
    build-essential cmake automake autoconf libtool flex bison libboost-all-dev \
    qtbase5-dev qt5-qmake libfontconfig1-dev libaudio-dev libxt-dev libglib2.0-dev \
    libxi-dev libxrender-dev python3 git

echo "=== 2/5 código oficial (github.com/rcsoccersim) ==="
for projeto in rcssserver rcssmonitor; do
    if [ ! -d "$projeto" ]; then
        git clone --depth 1 "https://github.com/rcsoccersim/$projeto.git"
    else
        echo "$projeto já baixado"
    fi
done

echo "=== 3/5 rcssserver (o servidor) ==="
# O Boost novo (1.89+) não tem mais a biblioteca boost_system (virou só cabeçalho);
# o rcssserver só pede o componente e não usa a biblioteca, então pedimos o Boost sem ele.
sed -i 's/find_package(Boost 1.44.0 COMPONENTS system REQUIRED)/find_package(Boost 1.44.0 REQUIRED)/' \
    rcssserver/CMakeLists.txt
cmake -S rcssserver -B rcssserver/build -DCMAKE_BUILD_TYPE=Release
cmake --build rcssserver/build -j"$(nproc)"

echo "=== 4/5 rcssmonitor (a janela com o campo) ==="
# O GCC 14+ recusa um trecho antigo do simdjson que vem com o monitor (-Wtemplate-body);
# o trecho nunca é usado, então desligamos só essa checagem.
cmake -S rcssmonitor -B rcssmonitor/build -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS="-Wno-template-body"
cmake --build rcssmonitor/build -j"$(nproc)"

echo "=== 5/5 jogador em C++ do framework BDI ==="
cmake -S "$FRAMEWORK_CPP" -B jogador_cpp -DCMAKE_BUILD_TYPE=Release
cmake --build jogador_cpp -j"$(nproc)" --target robocup

echo
echo "Pronto. Para ver uma partida: bash $AQUI/partida.sh  (no Windows: RoboCup.bat)"
