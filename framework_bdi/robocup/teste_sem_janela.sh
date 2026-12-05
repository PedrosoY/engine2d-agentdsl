#!/bin/bash
# Teste rápido sem o monitor: servidor com o juiz automático, o nosso jogador
# (Capivaras, mostrando o que faz) e um adversário igual (Rivais, calado), por N segundos.
# Com um time só o juiz automático não começa o jogo; por isso o adversário.
#
# Uso:  bash teste_sem_janela.sh [segundos] [c++]
# A pasta do servidor vem da variável PASTA (padrão: /mnt/c/robocup).
PASTA=${PASTA:-/mnt/c/robocup}
SEGUNDOS=${1:-20}
AQUI="$(cd "$(dirname "$0")" && pwd)"
JOGADOR_PY="$AQUI/../python/exemplos/robocup.py"
cd "$PASTA" || exit 1

./rcssserver/build/rcssserver server::game_logging=false server::text_logging=false \
    server::auto_mode=true server::connect_wait=10 server::kick_off_wait=20 > /tmp/servidor.log 2>&1 &
SERVIDOR=$!
sleep 1
timeout "$SEGUNDOS" python3 "$JOGADOR_PY" --time Rivais > /dev/null &
sleep 0.5
# -u / stdbuf: a saída aparece na hora (senão o timeout corta o que estava no buffer)
if [ "$2" = "c++" ]; then
    timeout "$SEGUNDOS" stdbuf -oL ./jogador_cpp/robocup 127.0.0.1 6000 Capivaras
else
    timeout "$SEGUNDOS" python3 -u "$JOGADOR_PY" --time Capivaras
fi
kill "$SERVIDOR" 2>/dev/null
sleep 1
echo "--- servidor ---"
grep -E "connected|Score|vs" /tmp/servidor.log
