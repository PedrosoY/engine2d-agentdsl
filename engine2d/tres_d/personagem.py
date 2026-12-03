"""Personagens que andam no mundo de blocos: colisão de uma caixa com os voxels e região de um tile
num tilemap (para os billboards)."""
from __future__ import annotations

import math

import numpy as np

GRAVIDADE = -26.0
RAIO, ALTURA = 0.28, 0.85
COLUNAS, LINHAS, TAM = 12, 11, 16     # tilemap da Kenney Tiny Dungeon (12 x 11 tiles de 16 px)


def uv_tile(i: int, colunas: int = COLUNAS, linhas: int = LINHAS, tam: int = TAM):
    """Região (u0, v0, u1, v1) do tile i no tilemap (a textura tem a linha 0 embaixo)."""
    c, l = i % colunas, i // colunas
    w, h = colunas * tam, linhas * tam
    e = 0.01
    return ((c * tam + e) / w, 1 - ((l + 1) * tam - e) / h, ((c + 1) * tam - e) / w, 1 - (l * tam + e) / h)


class Corpo:
    """Personagem que anda no mundo de blocos (colisão caixa x voxels, eixo por eixo)."""

    def __init__(self, mundo, x, y, z, tile, tamanho=1.0, voa=False):
        self.mundo = mundo
        self.p = np.array([x, y, z], dtype=float)
        self.vy = 0.0
        self.no_chao = False
        self.tile = tile
        self.tamanho = tamanho
        self.voa = voa
        self.espelhar = False
        self.inicio = self.p.copy()

    def colide(self, p) -> bool:
        m = self.mundo
        x0, x1 = math.floor(p[0] - RAIO), math.floor(p[0] + RAIO)
        y0, y1 = math.floor(p[1] + 1e-6), math.floor(p[1] + ALTURA)
        z0, z1 = math.floor(p[2] - RAIO), math.floor(p[2] + RAIO)
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                for z in range(z0, z1 + 1):
                    if m.solido(x, y, z):
                        return True
        return False

    def mover(self, dx, dz, dt, subir_degrau=True) -> bool:
        """Anda no plano; sobe sozinho degraus de 1 bloco. Devolve False se bateu em algo."""
        livre = True
        for eixo, d in ((0, dx), (2, dz)):
            if not d:
                continue
            novo = self.p.copy()
            novo[eixo] += d
            if not self.colide(novo):
                self.p = novo
            elif subir_degrau and self.no_chao:
                acima = novo.copy()
                acima[1] = math.floor(self.p[1] + 1e-6) + 1.0
                if not self.colide(acima):
                    self.p = acima
                else:
                    livre = False
            else:
                livre = False
        if self.voa:
            return livre
        self.vy += GRAVIDADE * dt
        novo = self.p.copy()
        novo[1] += self.vy * dt
        self.no_chao = False
        if self.colide(novo):
            if self.vy < 0:                       # pousou: os pés vão para o topo do bloco
                topo = novo.copy()
                topo[1] = math.floor(novo[1]) + 1.0
                novo = topo if not self.colide(topo) else self.p.copy()
                self.no_chao = True
            else:                                 # bateu a cabeça
                novo = self.p.copy()
            self.vy = 0.0
        self.p = novo
        return livre
