"""Gerador de cenários de blocos: ilhas flutuantes com morros, casas, árvores e uma torre com escada.

O mesmo gerador monta o mapa do demo jogável e os mundos grandes dos testes de estresse (basta
mudar o tamanho: o número de casas e árvores cresce com a área).
"""
from __future__ import annotations

import numpy as np

from .voxels import MundoVoxel

GRAMA, TERRA, PEDRA, TIJOLO, MADEIRA, FOLHAS, TELHADO, AREIA, TABUA, MUSGO = range(1, 11)
BASE = 10          # altura do "nível do mar" da ilha (o fundo dela fica abaixo disso)


def _suave(rng, tamanho, escala):
    """Ruído suave: grade grossa aleatória ampliada com interpolação bilinear."""
    n = max(2, tamanho // escala + 2)
    g = rng.random((n, n))
    t = np.linspace(0, n - 1.001, tamanho)
    i = t.astype(int)
    f = t - i
    a = g[i][:, i] * (1 - f)[None, :] + g[i][:, i + 1] * f[None, :]
    b = g[i + 1][:, i] * (1 - f)[None, :] + g[i + 1][:, i + 1] * f[None, :]
    return a * (1 - f)[:, None] + b * f[:, None]


def gerar_ilha(tamanho: int = 64, semente: int = 4, altura_max: int = 32, ilhas: int = 1, max_livres: int = 400):
    """Devolve (MundoVoxel, info). info traz as posições de casas, árvores, torre e pontos livres."""
    rng = np.random.default_rng(semente)
    S, Y = tamanho, altura_max
    blocos = np.zeros((S, Y, S), np.uint8)
    xs, zs = np.meshgrid(np.arange(S), np.arange(S), indexing="ij")
    morro = 0.6 * _suave(rng, S, 16) + 0.4 * _suave(rng, S, 6)
    # forma da ilha: um ou mais "centros" com queda suave até a borda
    mascara = np.zeros((S, S))
    centros = [(S / 2, S / 2)] if ilhas == 1 else [tuple(rng.uniform(S * 0.15, S * 0.85, 2)) for _ in range(ilhas)]
    raio = S * (0.46 if ilhas == 1 else 0.6 / np.sqrt(ilhas))
    for cx, cz in centros:
        d = np.hypot(xs - cx, zs - cz) / raio
        mascara = np.maximum(mascara, 1 - d)
    mascara += (_suave(rng, S, 8) - 0.5) * 0.25
    dentro = mascara > 0.05
    topo = (BASE + 1 + np.round(morro * 6 * np.clip(mascara * 2.2, 0, 1))).astype(int)
    fundo = (BASE - np.round(np.clip(mascara, 0, 1) ** 0.6 * 9 * (0.7 + 0.6 * _suave(rng, S, 5)))).astype(int)
    fundo = np.clip(fundo, 1, BASE)
    for x, z in zip(*np.nonzero(dentro)):
        t, f = topo[x, z], fundo[x, z]
        blocos[x, f:t - 3, z] = PEDRA
        blocos[x, max(f, t - 3):t - 1, z] = TERRA
        borda = mascara[x, z] < 0.14
        blocos[x, t - 1, z] = AREIA if borda else GRAMA
        if rng.random() < 0.04:
            blocos[x, f, z] = MUSGO
    alturas = np.where(dentro, topo, 0)
    info = {"casas": [], "arvores": [], "torre": None, "livres": [], "lampadas": []}

    ocupado = np.zeros((S, S), bool)
    ocupado[~(dentro & (mascara > 0.2))] = True

    def livre(x0, z0, w, d):
        if x0 < 1 or z0 < 1 or x0 + w >= S - 1 or z0 + d >= S - 1:
            return False
        return not ocupado[x0 - 1:x0 + w + 1, z0 - 1:z0 + d + 1].any()

    def chao(x0, z0, w, d):
        return int(alturas[x0:x0 + w, z0:z0 + d].max())

    def aplainar(x0, z0, w, d, h):
        for x in range(x0, x0 + w):
            for z in range(z0, z0 + d):
                blocos[x, h:, z] = 0
                blocos[x, h - 1, z] = GRAMA
                blocos[x, max(1, h - 4):h - 1, z] = np.where(blocos[x, max(1, h - 4):h - 1, z] == 0, TERRA,
                                                              blocos[x, max(1, h - 4):h - 1, z])
                alturas[x, z] = h

    # --- torre com escada em espiral (só no mapa do demo e nos mundos grandes, uma por ilha) ---------
    def torre(x0, z0):
        h = chao(x0, z0, 7, 7)
        aplainar(x0, z0, 7, 7, h)
        alto = min(Y - 4, h + 12)
        blocos[x0 + 2:x0 + 5, h:alto, z0 + 2:z0 + 5] = MUSGO
        # anel de degraus em volta do núcleo 3x3: sobe 1 bloco a cada passo
        anel = [(x0 + 1 + i, z0 + 1) for i in range(5)] + [(x0 + 5, z0 + 1 + i) for i in range(1, 5)] + \
               [(x0 + 5 - i, z0 + 5) for i in range(1, 5)] + [(x0 + 1, z0 + 5 - i) for i in range(1, 4)]
        y = h
        k = 0
        while y < alto - 1:
            x, z = anel[k % len(anel)]
            blocos[x, y, z] = TABUA
            k += 1
            y = h + k // 1
        blocos[x0 + 1:x0 + 6, alto - 1, z0 + 1:z0 + 6] = TABUA       # mirante no topo
        info["torre"] = (x0 + 3.5, alto, z0 + 3.5)
        info["lampadas"].append((x0 + 3.5, alto + 1.5, z0 + 3.5))
        ocupado[x0 - 1:x0 + 8, z0 - 1:z0 + 8] = True

    def casa(x0, z0, w, d):
        h = chao(x0, z0, w, d)
        aplainar(x0, z0, w, d, h)
        parede = 3
        blocos[x0:x0 + w, h:h + parede, z0:z0 + d] = TIJOLO
        blocos[x0 + 1:x0 + w - 1, h:h + parede, z0 + 1:z0 + d - 1] = 0          # oca
        blocos[x0 + w // 2, h:h + 2, z0] = 0                                   # porta
        blocos[x0, h + 1, z0 + d // 2] = 0                                     # janela
        for c in (x0, x0 + w - 1):
            for e in (z0, z0 + d - 1):
                blocos[c, h:h + parede, e] = MADEIRA
        # telhado em degraus (pirâmide)
        y = h + parede
        a, b, c, e = x0 - 1, z0 - 1, x0 + w + 1, z0 + d + 1
        while a < c and b < e and y < Y:
            blocos[max(a, 0):min(c, S), y, max(b, 0):min(e, S)] = TELHADO
            a, b, c, e, y = a + 1, b + 1, c - 1, e - 1, y + 1
        info["casas"].append((x0 + w / 2, h, z0 + d / 2, w, d))
        info["lampadas"].append((x0 + w / 2, h + 1.6, z0 - 1.2))
        ocupado[x0 - 1:x0 + w + 1, z0 - 1:z0 + d + 1] = True

    def arvore(x, z):
        h = int(alturas[x, z])
        if h <= 0 or h + 7 >= Y:
            return
        tronco = 3 + int(rng.integers(0, 2))
        blocos[x, h:h + tronco, z] = MADEIRA
        cy = h + tronco
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                for dy in range(-1, 2):
                    if abs(dx) + abs(dz) + abs(dy) <= 3 and 0 <= x + dx < S and 0 <= z + dz < S:
                        if blocos[x + dx, cy + dy, z + dz] == 0:
                            blocos[x + dx, cy + dy, z + dz] = FOLHAS
        blocos[x, cy + 1:cy + 2, z] = FOLHAS
        info["arvores"].append((x + 0.5, h, z + 0.5))
        ocupado[x - 1:x + 2, z - 1:z + 2] = True

    # posições: a torre perto do centro de cada ilha, casas e árvores espalhadas
    for cx, cz in centros:
        tx, tz = int(cx) + 3, int(cz) - 9
        if livre(tx, tz, 7, 7):
            torre(tx, tz)
    area = S * S
    for _ in range(int(area / 400)):
        w, d = int(rng.integers(5, 8)), int(rng.integers(5, 7))
        x0, z0 = (int(v) for v in rng.integers(2, S - 9, 2))
        if livre(x0, z0, w, d):
            casa(x0, z0, w, d)
    for _ in range(int(area / 60)):
        x, z = (int(v) for v in rng.integers(2, S - 3, 2))
        if livre(x, z, 1, 1) and mascara[x, z] > 0.15:
            arvore(x, z)
    livres = np.argwhere(~ocupado & dentro & (mascara > 0.25))
    rng.shuffle(livres)
    info["livres"] = [(int(x) + 0.5, int(alturas[x, z]), int(z) + 0.5) for x, z in livres[:max_livres]]
    return MundoVoxel(blocos), info
