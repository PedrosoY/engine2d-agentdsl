import math
import random

from Comum import criar_fumaca, faiscas
from engine2d import Componente
from engine2d.projeto import percepcao_dsl

# Crenças que este script coloca nos agentes (o compilador da DSL passa a conhecê-las)
percepcao_dsl("atingido", "num")
percepcao_dsl("tocando_jogador")
percepcao_dsl("jogador_perto")

CHANCE_POCAO = 0.008
CHANCE_IMA = 0.004


class Inimigo(Componente):
    """Vai em todo inimigo (prefabs). Gera as percepções do agente da DSL a cada quadro.

    O COMPORTAMENTO (perseguir, morder, atirar, morrer) está em Assets/Agentes/arena.agt.
    """

    CAMPOS = {"raio_toque": "float"}
    raio_toque = 30.0

    def iniciar(self):
        self.dano_acumulado = 0.0
        self.agente = self.obter("ComportamentoAgente")
        self.jogador = self.cena.encontrar("jogador")
        g = self.cena.servicos.get("gerente")
        if g is not None:
            g.inimigos_vivos += 1          # contador (mais barato que procurar pela tag a cada quadro)
        self._contado = g is not None

    def receber_dano(self, d):
        g = self.cena.servicos.get("gerente") if self.cena else None
        if g is not None:
            d /= g.resistencia_inimigos           # com o tempo os monstros aguentam mais
        self.dano_acumulado += d      # vários golpes no mesmo quadro viram um único evento

    def atualizar(self, dt):
        corpo = self.agente
        if corpo is None or not corpo._iniciado or self.jogador is None:
            return
        if self.dano_acumulado > 0:
            corpo.pulsar("atingido", (round(self.dano_acumulado, 1),))     # evento +atingido(D)
            self.dano_acumulado = 0.0
        jx, jy = self.jogador.transform.posicao_mundo
        x, y = self.transform.posicao_mundo
        d = math.hypot(jx - x, jy - y)
        percepcoes = set()
        if d < self.raio_toque * self.transform.escala_x + 22:
            percepcoes.add(("tocando_jogador", ()))
        alcance = corpo.crenca_num("alcance")      # crença alcance(R) escrita no .agt
        if alcance and d < alcance:
            percepcoes.add(("jogador_perto", ()))
        corpo.perceber(percepcoes)                 # só o que mudou vira evento (+b / -b)

    def ao_destruir(self):
        if self.cena is None or "gerente" not in self.cena.servicos:
            return
        g = self.cena.servicos["gerente"]
        if self._contado:
            g.inimigos_vivos -= 1
        if g.fim:
            return
        x, y = self.transform.posicao_mundo
        esc = self.transform.escala_x
        if esc >= 1.3:
            criar_fumaca(self.cena, x, y, 0.7 * esc)          # os grandes explodem em fumaça
        faiscas(self.cena, x, y, 6 + int(4 * esc))
        g.abates += 1
        r = random.random()
        if r < CHANCE_POCAO or r > 1 - CHANCE_IMA:
            from Itens import criar_item
            criar_item(self.cena, "pocao" if r < CHANCE_POCAO else "ima", x, y)
