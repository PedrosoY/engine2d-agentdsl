"""Mapa pintado 2.5D de Cristais de Aurel.

O chão é uma imagem montada com os tiles da Kenney Tiny Town (grama, flores, caminhos de terra e
pedra) e colada num plano; casas, árvores, cercas e o castelo são imagens em pé (billboards); atrás
do mapa ficam fundos pintados (Kenney Background Elements). Tudo o que fica de pé está num único
atlas de texturas, para os billboards irem numa chamada de desenho só.

1 tile = 1 unidade do mundo. x cresce para o leste e z para o sul; a câmera olha para o norte.
"""
from __future__ import annotations

import random
from pathlib import Path

import numpy as np
from PIL import Image

from engine2d.textura import Textura
from engine2d.tres_d.renderizador3d import Malha

SPRITES = Path(__file__).resolve().parents[1] / "Sprites"
TAM = 16

# --- composições de tiles da Tiny Town (linhas de cima para baixo) ---------------------------------
CASAS = {
    "casa_cinza": [[48, 49, 50], [60, 61, 62], [72, 86, 73]],
    "casa_vermelha": [[52, 53, 54], [64, 67, 66], [76, 90, 77]],
    "casa_cinza_pedra": [[48, 49, 50], [60, 63, 62], [76, 89, 77]],
    "casa_larga": [[52, 53, 53, 54], [64, 65, 65, 66], [72, 86, 87, 73]],
}
ARVORES_VERDES = [4, 5, 16, 28]
ARVORES_OUTONO = [3, 15, 27]
FUNDOS = {"fundo_floresta": "colored_forest.png", "fundo_castelo": "colored_castle.png",
          "fundo_arvores": "colored_talltrees.png"}


def _tile(folha, i):
    c, l = i % 12, i // 12
    return folha.crop((c * TAM, l * TAM, c * TAM + TAM, l * TAM + TAM))


def _compor(folha, linhas):
    h, w = len(linhas), max(len(r) for r in linhas)
    img = Image.new("RGBA", (w * TAM, h * TAM), (0, 0, 0, 0))
    for y, linha in enumerate(linhas):
        for x, i in enumerate(linha):
            img.alpha_composite(_tile(folha, i), (x * TAM, y * TAM))
    return img


class Atlas:
    """Junta várias imagens numa textura (prateleiras) e guarda a região (u0, v0, u1, v1) de cada."""

    def __init__(self, largura=2048):
        self.largura = largura
        self.imagens: dict[str, Image.Image] = {}

    def add(self, nome, img):
        self.imagens[nome] = img.convert("RGBA")

    def montar(self):
        itens = sorted(self.imagens.items(), key=lambda kv: -kv[1].height)
        x = y = alt_linha = 0
        pos = {}
        for nome, img in itens:
            if x + img.width > self.largura:
                x, y, alt_linha = 0, y + alt_linha + 2, 0
            pos[nome] = (x, y, img.width, img.height)
            x += img.width + 2
            alt_linha = max(alt_linha, img.height)
        altura = 1 << (y + alt_linha).bit_length()
        folha = Image.new("RGBA", (self.largura, altura), (0, 0, 0, 0))
        for nome, (px, py, w, h) in pos.items():
            folha.paste(self.imagens[nome], (px, py))
        self.uv = {}
        e = 0.35
        for nome, (px, py, w, h) in pos.items():
            self.uv[nome] = ((px + e) / self.largura, 1 - (py + h - e) / altura,
                             (px + w - e) / self.largura, 1 - (py + e) / altura)
        self.tamanho = {nome: (w, h) for nome, (_, _, w, h) in pos.items()}
        pixels = np.asarray(folha.transpose(Image.FLIP_TOP_BOTTOM), dtype=np.uint8)
        self.textura = Textura(pixels, nome="atlas_rpg", filtro_suave=False)
        return self


def montar_atlas():
    dungeon = Image.open(SPRITES / "personagens.png").convert("RGBA")
    cidade = Image.open(SPRITES / "vila.png").convert("RGBA")
    at = Atlas()
    for i in range(132):
        at.add(f"d{i}", _tile(dungeon, i))
        at.add(f"t{i}", _tile(cidade, i))
    for nome, linhas in CASAS.items():
        at.add(nome, _compor(cidade, linhas))
    at.add("castelo", Image.open(SPRITES / "castelo.png"))
    for nome, arq in FUNDOS.items():
        at.add(nome, Image.open(SPRITES / arq).convert("RGBA").resize((512, 512), Image.LANCZOS))
    return at.montar()


# --------------------------------------------------------------------------------------------------
class Objeto:
    """Algo de pé no mapa: imagem, tamanho no mundo e a caixa que faz sombra / bloqueia a passagem."""

    def __init__(self, sprite, x, z, largura, altura, sombra=None, bloqueia=True):
        self.sprite, self.x, self.z = sprite, x, z
        self.largura, self.altura = largura, altura
        self.sombra = sombra          # (meia largura, altura, meia profundidade) ou None
        self.bloqueia = bloqueia


class Mapa:
    def __init__(self, largura=60, profundidade=48, semente=7):
        self.W, self.D = largura, profundidade
        self.rng = random.Random(semente)
        self.chao = np.zeros((self.D, self.W), np.int16)      # tile do chão [z, x]
        self.terra = np.zeros((self.D, self.W), bool)
        self.pedra = np.zeros((self.D, self.W), bool)
        self.solido = np.zeros((self.D, self.W), bool)
        self.objetos: list[Objeto] = []
        self.livres: list[tuple] = []
        self._desenhar()

    # --- montagem --------------------------------------------------------------------------------
    def _caminho(self, pontos, largura=2):
        for (x0, z0), (x1, z1) in zip(pontos, pontos[1:]):
            n = max(abs(x1 - x0), abs(z1 - z0))
            for k in range(n + 1):
                x = round(x0 + (x1 - x0) * k / max(1, n))
                z = round(z0 + (z1 - z0) * k / max(1, n))
                self.terra[max(0, z):z + largura, max(0, x):x + largura] = True

    def _por(self, obj, pegada=None):
        """Coloca um objeto; ``pegada`` = (x0, z0, x1, z1) de tiles que ficam bloqueados."""
        self.objetos.append(obj)
        if pegada and obj.bloqueia:
            x0, z0, x1, z1 = pegada
            self.solido[max(0, z0):z1, max(0, x0):x1] = True

    def _livre_para(self, x0, z0, x1, z1):
        if x0 < 1 or z0 < 1 or x1 > self.W - 1 or z1 > self.D - 1:
            return False
        return not (self.solido[z0:z1, x0:x1].any() or self.terra[z0:z1, x0:x1].any()
                    or self.pedra[z0:z1, x0:x1].any())

    def _arvore(self, x, z, outono=False, tam=None):
        tile = self.rng.choice(ARVORES_OUTONO if outono else ARVORES_VERDES)
        s = tam or self.rng.uniform(1.4, 2.0)
        self._por(Objeto(f"t{tile}", x + 0.5, z + 0.75, s, s, (0.3, s * 0.85, 0.3)), (x, z, x + 1, z + 1))

    def _casa(self, nome, x, z):
        """x, z = canto de baixo à esquerda da fachada (a porta fica na linha z)."""
        w = len(CASAS[nome][0])
        h = len(CASAS[nome])
        self._por(Objeto(nome, x + w / 2, z + 1.0, w, h, (w / 2, h * 0.75, 1.0)), (x, z - 2, x + w, z + 1))
        return (x + w // 2 + 0.5, z + 1.6)          # na frente da porta

    def _desenhar(self):
        W, D, rng = self.W, self.D, self.rng
        # caminhos: vila (sudoeste) -> estrada para o norte até o castelo, desvios para leste e oeste
        self.vila = (15.0, 37.0)
        self._caminho([(6, 38), (40, 38)], 2)
        self._caminho([(30, 38), (30, 10)], 2)
        self._caminho([(30, 24), (50, 24), (50, 16)], 2)
        self._caminho([(30, 28), (10, 28), (10, 14)], 2)
        self.pedra[33:41, 10:21] = True                     # praça de pedra da vila
        self.terra &= ~self.pedra

        # castelo do Capitão no alto do mapa
        self._por(Objeto("castelo", 31.0, 9.0, 8.0, 7.1, (3.5, 5.0, 1.2)), (27, 5, 35, 9))
        self.portao = (31.0, 9.6)
        self.terra[9:11, 29:33] = True

        # vila: casas em volta da praça
        self.portas = {
            "pousada": self._casa("casa_vermelha", 9, 32),
            "loja": self._casa("casa_cinza_pedra", 17, 32),
            "casa1": self._casa("casa_larga", 4, 43),
            "casa2": self._casa("casa_cinza", 22, 43),
        }
        for x in range(23, 29):                              # cerca e colmeias na horta
            tile = 44 if x == 23 else (46 if x == 28 else 45)
            self._por(Objeto(f"t{tile}", x + 0.5, 34.8, 1, 1, (0.5, 0.5, 0.1)), (x, 34, x + 1, 35))
        for x in (24, 26):
            self._por(Objeto("t94", x + 0.5, 33.6, 1.0, 1.0, (0.35, 0.6, 0.35)), (x, 33, x + 1, 34))
        self._por(Objeto("t83", 33.5, 36.8, 1, 1, None, False))         # placa na estrada
        self._por(Objeto("t104", 15.5, 36.4, 1.1, 1.1, (0.4, 0.8, 0.4)), (15, 36, 16, 37))   # poço

        # borda de árvores e bosques: verde a oeste/sul, outono a leste/norte
        for x in range(W):
            for z in range(D):
                if min(x, z, W - 1 - x, D - 1 - z) < 2 and not self.solido[z, x]:
                    self.terra[z, x] = self.pedra[z, x] = False
                    self._arvore(x, z, outono=(x > W * 0.6 or z < D * 0.3))
        bosques = [(14, 14, 7, False), (46, 10, 6, True), (44, 32, 5, False), (20, 22, 4, False),
                   (52, 38, 4, True), (38, 16, 4, True)]
        for cx, cz, r, outono in bosques:
            for _ in range(r * r):
                x = int(cx + rng.gauss(0, r * 0.6))
                z = int(cz + rng.gauss(0, r * 0.6))
                if self._livre_para(x, z, x + 1, z + 1):
                    self._arvore(x, z, outono)
        for _ in range(60):                                  # árvores soltas
            x, z = rng.randrange(3, W - 3), rng.randrange(3, D - 3)
            if self._livre_para(x - 1, z - 1, x + 2, z + 2) and abs(x - self.vila[0]) + abs(z - self.vila[1]) > 9:
                self._arvore(x, z, outono=z < D * 0.35)

        # chão: grama com tufos e flores, terra com bordas (autotile 3x3), pedra na praça
        for z in range(D):
            for x in range(W):
                if self.pedra[z, x]:
                    self.chao[z, x] = 43
                elif self.terra[z, x]:
                    n = z > 0 and self.terra[z - 1, x]
                    s = z < D - 1 and self.terra[z + 1, x]
                    o = x > 0 and self.terra[z, x - 1]
                    l = x < W - 1 and self.terra[z, x + 1]
                    linha = 12 if not n else (36 if not s else 24)
                    self.chao[z, x] = linha + (0 if not o else (2 if not l else 1))
                else:
                    r = rng.random()
                    self.chao[z, x] = 2 if r < 0.05 else (1 if r < 0.2 else 0)
        livres = [(x + 0.5, z + 0.5) for z in range(3, D - 3) for x in range(3, W - 3)
                  if not self.solido[z - 1:z + 2, x - 1:x + 2].any()]
        rng.shuffle(livres)
        self.livres = livres

    # --- consultas -----------------------------------------------------------------------------------
    def bloqueado(self, x, z, raio=0.28):
        for px in (x - raio, x + raio):
            for pz in (z - raio, z + raio):
                i, k = int(np.floor(px)), int(np.floor(pz))
                if not (0 <= i < self.W and 0 <= k < self.D) or self.solido[k, i]:
                    return True
        return False

    def regiao(self, x, z):
        """0 perto da vila (sul), 1 no meio do mapa, 2 no norte (perto do castelo)."""
        return 0 if z > 29 else (1 if z > 17 else 2)

    # --- GPU -----------------------------------------------------------------------------------------
    def textura_chao(self):
        folha = Image.open(SPRITES / "vila.png").convert("RGBA")
        img = Image.new("RGBA", (self.W * TAM, self.D * TAM))
        cache = {}
        for z in range(self.D):
            for x in range(self.W):
                t = int(self.chao[z, x])
                if t not in cache:
                    base = _tile(folha, 0) if t in (1, 2, 43) or 12 <= t <= 38 else Image.new("RGBA", (16, 16))
                    tile = base.copy()
                    tile.alpha_composite(_tile(folha, t))
                    cache[t] = tile
                img.paste(cache[t], (x * TAM, z * TAM))
        pixels = np.asarray(img.transpose(Image.FLIP_TOP_BOTTOM), dtype=np.uint8)
        return Textura(pixels, nome="chao", filtro_suave=False)

    def malhas_chao(self, pedaco=8):
        return malhas_plano(self.W, self.D, pedaco)


def malhas_plano(W, D, pedaco=8, uv_escala=None):
    """Plano y = 0 de W x D dividido em pedaços (cada um com a sua AABB, para o frustum culling)."""
    malhas = []
    for z0 in range(0, D, pedaco):
        for x0 in range(0, W, pedaco):
            x1, z1 = min(W, x0 + pedaco), min(D, z0 + pedaco)
            cantos = [(x0, z1), (x1, z1), (x1, z0), (x0, z0)]        # anti-horário visto de cima
            v = np.zeros((4, 11), np.float32)
            for k, (x, z) in enumerate(cantos):
                u, vv = x / W, 1 - z / D
                if uv_escala:
                    u, vv = x / uv_escala, z / uv_escala
                v[k] = (x, 0, z, 0, 1, 0, u, vv, 1, 1, 1)
            idx = np.array([0, 1, 2, 0, 2, 3], np.uint32)
            malhas.append(Malha(v, idx, (x0, -0.05, z0), (x1, 0.05, z1)))
    return malhas


def textura_campo(semente=3, tiles=16, outono=False):
    """Chão do palco de batalha: grama com tufos e flores (uma imagem de tiles x tiles)."""
    folha = Image.open(SPRITES / "vila.png").convert("RGBA")
    rng = random.Random(semente)
    img = Image.new("RGBA", (tiles * TAM, tiles * TAM))
    for z in range(tiles):
        for x in range(tiles):
            r = rng.random()
            t = 2 if r < 0.06 else (1 if r < 0.25 else 0)
            tile = _tile(folha, 0).copy()
            tile.alpha_composite(_tile(folha, t))
            img.paste(tile, (x * TAM, z * TAM))
    if outono:
        arr = np.asarray(img).astype(np.float32)
        arr[..., 0] *= 1.25
        arr[..., 2] *= 0.7
        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    return Textura(np.asarray(img.transpose(Image.FLIP_TOP_BOTTOM), dtype=np.uint8), nome="campo",
                   filtro_suave=False)
