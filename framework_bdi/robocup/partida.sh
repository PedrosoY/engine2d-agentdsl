#!/bin/bash
# Abre uma partida: servidor + monitor (a janela com o campo) + dois times feitos com
# o framework BDI (Capivaras x Rivais).
#
# Uso:  bash partida.sh [jogadores_por_time] [c++]
#   jogadores_por_time: padrão 1 (até 11)
#   c++: as Capivaras usam o jogador em C++ (os Rivais continuam em Python)
# A pasta do servidor vem da variável PASTA (padrão: /mnt/c/robocup).
# O juiz começa o jogo sozinho quando os dois times entram; para encerrar, feche o monitor.
PASTA=${PASTA:-/mnt/c/robocup}
JOGADORES=${1:-1}
AQUI="$(cd "$(dirname "$0")" && pwd)"
JOGADOR_PY="$AQUI/../python/exemplos/robocup.py"
cd "$PASTA" || exit 1

# game_logging/text_logging: sem os arquivos de log da partida (.rcg/.rcl);
# auto_mode: o juiz dá o pontapé inicial sozinho quando os dois times entram.
./rcssserver/build/rcssserver server::game_logging=false server::text_logging=false \
    server::auto_mode=true server::connect_wait=10 server::kick_off_wait=30 &
SERVIDOR=$!
sleep 2
./rcssmonitor/build/rcssmonitor &
MONITOR=$!
sleep 2

for numero in $(seq 1 "$JOGADORES"); do
    if [ "$2" = "c++" ]; then
        ./jogador_cpp/robocup 127.0.0.1 6000 Capivaras > /dev/null &
    else
        python3 "$JOGADOR_PY" --time Capivaras > /dev/null &
    fi
    sleep 0.3
    python3 "$JOGADOR_PY" --time Rivais > /dev/null &
    sleep 0.3
done

echo "Partida aberta. Para encerrar, feche a janela do monitor."
wait "$MONITOR"
kill "$SERVIDOR" 2>/dev/null
pkill -f exemplos/robocup.py 2>/dev/null
pkill -f jogador_cpp/robocup 2>/dev/null
