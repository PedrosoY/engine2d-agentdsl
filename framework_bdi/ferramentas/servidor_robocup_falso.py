"""Um rcssserver de mentira, só para testar o exemplo do RoboCup sem Linux.

Fala o mesmo protocolo UDP do RoboCup Soccer Simulation 2D (init, see,
sense_body, hear, dash, turn, kick, say), mas com uma física bem simples e
SEM relógio: ele espera o comando do jogador antes de passar para o próximo
ciclo. Por isso a partida é sempre igual, e dá para comparar a saída do
cliente em Python com a do cliente em C++.

Uso:   python servidor_robocup_falso.py [--ciclos 300] [--porta 6000]
"""

import argparse
import math
import socket

COMPRIMENTO_DO_CAMPO = 52.5     # o gol direito fica em x = 52.5
LARGURA_DO_GOL = 7.0            # metade da boca do gol
ALCANCE_DO_CHUTE = 1.0          # bola mais perto que isto pode ser chutada
CONE_DE_VISAO = 45              # vê objetos até 45 graus para cada lado
SENTE_DE_PERTO = 3.0            # mais perto que isto, sente o objeto mesmo fora do cone (nome em maiúscula)
# onde a bola começa em cada jogada (de lado e atrás, para o jogador ter que girar e procurar)
POSICOES_DA_BOLA = [(0.0, 8.0), (-18.0, -6.0), (5.0, -14.0), (-4.0, 12.0)]


def normalizar(angulo):
    while angulo > 180:
        angulo -= 360
    while angulo < -180:
        angulo += 360
    return angulo


class Mundo:
    def __init__(self):
        self.jogador = [-10.0, 0.0]
        self.corpo = 0.0                   # para onde o jogador olha, em graus
        self.bola = list(POSICOES_DA_BOLA[0])
        self.velocidade_da_bola = [0.0, 0.0]
        self.gols = 0

    def visto(self, x, y):
        """(distância, direção, dentro_do_cone) de um ponto, ou None se não vê nem sente."""
        dx, dy = x - self.jogador[0], y - self.jogador[1]
        direcao = round(normalizar(math.degrees(math.atan2(dy, dx)) - self.corpo))
        distancia = round(math.hypot(dx, dy), 1)
        if abs(direcao) <= CONE_DE_VISAO:
            return distancia, direcao, True
        if distancia <= SENTE_DE_PERTO:
            return distancia, direcao, False
        return None

    def mensagem_see(self, ciclo):
        partes = []
        gol = self.visto(COMPRIMENTO_DO_CAMPO, 0)
        if gol and gol[2]:
            partes.append(f"((g r) {gol[0]} {gol[1]})")
        bola = self.visto(*self.bola)
        if bola:
            nome = "b" if bola[2] else "B"
            partes.append(f"(({nome}) {bola[0]} {bola[1]})")
        return f"(see {ciclo} {' '.join(partes)})"

    def aplicar(self, comando):
        palavras = comando.strip("()").split()
        if not palavras:
            return
        if palavras[0] == "turn":
            self.corpo = normalizar(self.corpo + float(palavras[1]))
        elif palavras[0] == "dash":
            passo = min(1.0, float(palavras[1]) * 0.01)
            self.jogador[0] += passo * math.cos(math.radians(self.corpo))
            self.jogador[1] += passo * math.sin(math.radians(self.corpo))
        elif palavras[0] == "kick":
            distancia = math.hypot(self.bola[0] - self.jogador[0], self.bola[1] - self.jogador[1])
            if distancia <= ALCANCE_DO_CHUTE:
                forca = float(palavras[1]) * 0.027
                direcao = math.radians(self.corpo + float(palavras[2]))
                self.velocidade_da_bola = [forca * math.cos(direcao), forca * math.sin(direcao)]

    def avancar(self):
        """Move a bola um ciclo. Devolve True se foi gol."""
        self.bola[0] += self.velocidade_da_bola[0]
        self.bola[1] += self.velocidade_da_bola[1]
        self.velocidade_da_bola = [v * 0.94 for v in self.velocidade_da_bola]
        if self.bola[0] > COMPRIMENTO_DO_CAMPO and abs(self.bola[1]) < LARGURA_DO_GOL:
            self.gols += 1
            self.bola = list(POSICOES_DA_BOLA[self.gols % len(POSICOES_DA_BOLA)])
            self.velocidade_da_bola = [0.0, 0.0]
            self.jogador = [-10.0, 0.0]
            self.corpo = 0.0
            return True
        return False


def main():
    argumentos = argparse.ArgumentParser()
    argumentos.add_argument("--ciclos", type=int, default=300)
    argumentos.add_argument("--porta", type=int, default=6000)
    opcoes = argumentos.parse_args()

    recepcao = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    recepcao.bind(("127.0.0.1", opcoes.porta))
    print(f"servidor falso esperando o (init ...) na porta {opcoes.porta}")
    mensagem, cliente = recepcao.recvfrom(8192)
    print("recebeu:", mensagem.decode().strip("\0"))

    # Como o rcssserver: responde de uma porta NOVA, e a conversa continua por ela.
    conversa = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    conversa.bind(("127.0.0.1", 0))
    conversa.settimeout(2.0)

    def enviar(texto):
        conversa.sendto((texto + "\0").encode(), cliente)

    enviar("(init l 1 before_kick_off)")
    enviar("(hear 0 referee play_on)")

    mundo = Mundo()
    for ciclo in range(1, opcoes.ciclos + 1):
        enviar(mundo.mensagem_see(ciclo))
        enviar(f"(sense_body {ciclo} (view_mode high normal) (stamina 8000 1))")
        try:
            while True:                                # lê até achar um comando de corpo
                comando = conversa.recv(8192).decode().strip("\0")
                if comando.startswith("(say"):
                    texto = comando[len("(say "):-1].strip('"')
                    enviar(f'(hear {ciclo} self "{texto}")')
                    continue
                if not comando.startswith("(move"):
                    mundo.aplicar(comando)
                    break
        except socket.timeout:
            pass                                       # o jogador não mandou nada neste ciclo
        if mundo.avancar():
            print(f"ciclo {ciclo}: GOL! ({mundo.gols})")
    enviar(f"(hear {opcoes.ciclos} referee time_over)")
    print(f"fim: {mundo.gols} gols em {opcoes.ciclos} ciclos")


if __name__ == "__main__":
    main()
