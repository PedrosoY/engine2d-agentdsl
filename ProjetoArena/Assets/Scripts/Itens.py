"""Itens que caem dos inimigos: poção (cura), ímã (puxa todos os cristais) e baú (sobe de nível).

Também a ação da DSL ``soltar_bau`` (chefes, demônios e o mímico deixam um baú)."""
import math
import random

from Comum import faiscas
from engine2d import Componente, SpriteRenderer
from engine2d.projeto import acao_dsl

ITENS = {
    "pocao": ("Assets/Sprites/Itens/pocao.png", 0.6),
    "ima": ("Assets/Sprites/Icones/ima.png", 0.55),
    "bau": ("Assets/Sprites/Itens/bau.png", 0.8),
}


class Item(Componente):
    CAMPOS = {"tipo": "str"}
    tipo = "pocao"

    def iniciar(self):
        self.jogador = self.cena.encontrar("jogador")
        self.t = random.uniform(0, 6.28)
        self.y0 = self.transform.y

    def atualizar(self, dt):
        self.t += dt
        self.transform.y = self.y0 + math.sin(self.t * 3) * 4        # flutua
        jx, jy = self.jogador.transform.posicao_mundo
        x, y = self.transform.posicao_mundo
        if math.hypot(jx - x, jy - y) < 34:
            self.pegar()

    def pegar(self):
        g = self.cena.servicos["gerente"]
        j = g.jogador
        x, y = self.transform.posicao_mundo
        if self.tipo == "pocao":
            j.vida = min(j.vida_max, j.vida + 35)
            faiscas(self.cena, x, y, 18, cor=(1.0, 0.3, 0.35))
        elif self.tipo == "ima":
            for gema in self.cena.componentes_do_tipo("Gema"):
                gema.atraida = True
            faiscas(self.cena, x, y, 18, cor=(0.5, 0.8, 1.0))
        elif self.tipo == "bau":
            g.subir_nivel()
            faiscas(self.cena, x, y, 40, cor=(1.0, 0.85, 0.3))
        self.gameobject.destruir()


def criar_item(cena, tipo, x, y):
    imagem, escala = ITENS[tipo]
    cena.criar(f"item {tipo}", x, y, escala=escala, tag="item", componentes=[
        SpriteRenderer(imagem=imagem, camada=1, receber_luz=False), Item(tipo=tipo)])


@acao_dsl("soltar_bau", descricao="deixa um baú do tesouro onde o inimigo está (sobe de nível ao pegar)")
def soltar_bau(corpo, agente):
    x, y = corpo.transform.posicao_mundo
    criar_item(corpo.cena, "bau", x, y)
