"""Exemplo: um jogador do RoboCup Soccer Simulation 2D feito com a biblioteca bdi.

O jogador está em AgentSpeak: agentes/jogador.asl (o mesmo arquivo da versão em C++).
A biblioteca não sabe nada de futebol. Tudo do RoboCup fica neste arquivo,
na classe CampoRoboCup (um Ambiente como outro qualquer):
  - perceber: transforma o que o servidor mandou ("see") em crenças
    bola(Distancia, Direcao), bola_no_pe e gol(Distancia, Direcao);
  - correr, girar, chutar: as ações do .asl, que viram os comandos dash, turn e kick;
  - entregar: o .send vira um "say" (é o único jeito de falar com o
    time no RoboCup); quando chega um "hear" de um colega, vira crença.

Quem manda no tempo é o servidor: a cada "sense_body" (um por ciclo de
100 ms) o jogador roda agente.ciclo(), que faz no máximo uma ação.

Rodar (com o rcssserver ou com ferramentas/servidor_robocup_falso.py rodando):
    python exemplos/robocup.py [--host 127.0.0.1] [--porta 6000] [--time Capivaras] [--rastro]
Para um time inteiro, rode 11 vezes (cada jogador é um programa separado).
A versão em C++ (cpp/exemplos/robocup.cpp) faz exatamente o mesmo.
"""

import argparse
import os
import re
import socket
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, ".."))
PASTA_AGENTES = os.path.join(AQUI, "..", "..", "agentes")

import bdi  # noqa: E402
from bdi import Ambiente, Crenca, formatar_termo  # noqa: E402

TAMANHO_MAXIMO_DO_SAY = 10      # o servidor corta mensagens maiores (say_msg_size)
BOLA_NO_PE = 1.0                # mais perto que isto, dá para chutar


def ler_numero(texto):
    """'12.5' -> 12.5; textos que não são número ficam como estão."""
    try:
        return float(texto)
    except ValueError:
        return texto


class CampoRoboCup(Ambiente):
    def __init__(self, host, porta):
        super().__init__()
        self.conexao = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.conexao.settimeout(5.0)
        self.servidor = (host, porta)
        self.bola = None            # (distância, direção) no último "see", ou None
        self.gol = None
        self.lado = "l"
        self.acabou = False

    # ----- conversa com o servidor ---------------------------------------------------
    def enviar(self, texto):
        self.conexao.sendto((texto + "\0").encode(), self.servidor)

    def receber(self):
        """Próxima mensagem do servidor, ou None se ele ficou 5 s calado."""
        try:
            dados, self.servidor = self.conexao.recvfrom(8192)   # responde pela porta nova
        except socket.timeout:
            return None
        return dados.decode().strip("\0")

    def entrar_em_campo(self, time):
        self.enviar(f"(init {time} (version 19))")
        resposta = self.receber() or ""
        partes = resposta.strip("()").split()          # (init l 1 before_kick_off)
        self.lado = partes[1]
        print(f"entrou no time {time}, lado {self.lado}, camisa {partes[2]}")
        self.enviar("(move -10 0)")

    def ler_visao(self, mensagem):
        """(see 12 ((g r) 40.1 3) ((b) 5.2 -20) ...) -> guarda bola e gol adversário.

        A bola fora do cone de visão, mas bem perto, vem como (B): o jogador a sente.
        """
        gol_adversario = "g r" if self.lado == "l" else "g l"
        self.bola = self.procurar(mensagem, "b") or self.procurar(mensagem, "B")
        self.gol = self.procurar(mensagem, gol_adversario)

    @staticmethod
    def procurar(mensagem, objeto):
        achado = re.search(r"\(\(" + objeto + r"\) ([-\d.]+) ([-\d.]+)", mensagem)
        if achado is None:
            return None
        return float(achado.group(1)), float(achado.group(2))

    def ler_audicao(self, mensagem, agente):
        """(hear 10 referee time_over) ou (hear 10 -30 our 7 "tenho_bola")."""
        juiz = re.match(r"\(hear \d+ referee (\w+)\)", mensagem)
        if juiz:
            print("juiz: " + juiz.group(1))               # play_on, goal_l_1, kick_in_r...
            self.acabou = juiz.group(1) == "time_over"
            return
        colega = re.match(r'\(hear \d+ [-\d.]+ our (\d+) "([^"]*)"\)', mensagem)
        if colega:
            palavras = colega.group(2).split()
            crenca = Crenca(palavras[0], [ler_numero(p) for p in palavras[1:]])
            agente.receber(crenca, "jogador" + colega.group(1))

    # ----- o que a biblioteca pede ---------------------------------------------------
    def perceber(self, agente):
        crencas = []
        if self.bola is not None:
            crencas.append(Crenca("bola", [self.bola[0], self.bola[1]]))
            if self.bola[0] < BOLA_NO_PE:
                crencas.append(Crenca("bola_no_pe"))
        if self.gol is not None:
            crencas.append(Crenca("gol", [self.gol[0], self.gol[1]]))
        return crencas

    # ----- as ações do jogador.asl ----------------------------------------------------
    def correr(self, agente, potencia):
        self.comando("dash", potencia)

    def girar(self, agente, angulo):
        self.comando("turn", angulo)
        self.lembrar_giro(angulo)

    def chutar(self, agente, potencia, direcao):
        self.comando("kick", potencia, direcao)
        self.bola = None            # a bola saiu do pé: só sabemos onde está no próximo "see"

    def comando(self, nome, *argumentos):
        texto = "(" + nome + " " + " ".join(formatar_termo(a) for a in argumentos) + ")"
        print("ciclo " + str(self.ciclo_atual) + ": " + texto)
        self.enviar(texto)

    def lembrar_giro(self, angulo):
        """A visão chega a cada 150 ms, mas o corpo age a cada 100 ms. Sem isto, o jogador
        gira duas vezes com a mesma visão velha e passa do ponto. Então, até o próximo
        "see", corrigimos de cabeça para onde a bola e o gol ficaram depois do giro."""
        if self.bola is not None:
            self.bola = (self.bola[0], self.bola[1] - angulo)
        if self.gol is not None:
            self.gol = (self.gol[0], self.gol[1] - angulo)

    def entregar(self, remetente, destino, crenca):
        """No RoboCup não dá para escolher quem ouve: o 'say' vai para quem estiver perto."""
        texto = " ".join([crenca.predicado] + [formatar_termo(a) for a in crenca.argumentos])
        if len(texto) > TAMANHO_MAXIMO_DO_SAY:
            return False
        self.enviar('(say "' + texto + '")')
        return True


def main():
    argumentos = argparse.ArgumentParser()
    argumentos.add_argument("--host", default="127.0.0.1")
    argumentos.add_argument("--porta", type=int, default=6000)
    argumentos.add_argument("--time", default="Capivaras")
    argumentos.add_argument("--rastro", action="store_true")
    opcoes = argumentos.parse_args()

    campo = CampoRoboCup(opcoes.host, opcoes.porta)
    jogador = bdi.ler_asl(os.path.join(PASTA_AGENTES, "jogador.asl"), rastro=opcoes.rastro)
    campo.adicionar_agente(jogador)
    campo.entrar_em_campo(opcoes.time)

    while not campo.acabou:
        mensagem = campo.receber()
        if mensagem is None:
            print("o servidor parou de responder")
            break
        if mensagem.startswith("(see "):
            campo.ler_visao(mensagem)
        elif mensagem.startswith("(hear "):
            campo.ler_audicao(mensagem, jogador)
        elif mensagem.startswith("(sense_body "):
            campo.ciclo_atual = int(mensagem.split()[1])
            jogador.ciclo()                             # um ciclo do servidor = um ciclo do agente
    print("fim de jogo")


if __name__ == "__main__":
    main()
