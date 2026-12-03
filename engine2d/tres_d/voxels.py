"""Mundo de blocos (voxels): malhas por pedaço ("chunk"), atlas de texturas gerado por código e as
caixas que projetam sombra.

O mundo é uma grade 3D ``blocos[x, y, z]`` (0 = vazio, >0 = tipo do bloco), com Y para cima. Ele é
dividido em pedaços de 16 x 16 colunas; cada pedaço vira UMA malha na GPU com a sua AABB, que é a
unidade do frustum culling (um pedaço fora da tela não gera nenhuma chamada de desenho).

Só as faces visíveis entram na malha: a face de um bloco é descartada quando o vizinho daquele lado
também é sólido (remoção de faces escondidas). Tudo é vetorizado no NumPy.
"""
from __future__ import annotations

import numpy as np

TAM_TILE = 16          # pixels de cada imagem do atlas
TAM_PEDACO = 16        # colunas por lado de um pedaço (chunk)
FLOATS_VERTICE = 11    # posição (3) + normal (3) + uv (2) + cor (3)

# Tipos de bloco: nome e qual imagem do atlas vai no topo, nos lados e embaixo.
TIPOS = {
    1: ("grama", 0, 1, 2),
    2: ("terra", 2, 2, 2),
    3: ("pedra", 3, 3, 3),
    4: ("tijolo", 4, 4, 4),
    5: ("madeira", 5, 6, 5),
    6: ("folhas", 7, 7, 7),
    7: ("telhado", 8, 8, 8),
    8: ("areia", 9, 9, 9),
    9: ("tábua", 10, 10, 10),
    10: ("pedra musgo", 11, 11, 11),
}
N_TILES = 12

# Cantos das 6 faces (no sentido anti-horário visto de fora; os dois primeiros embaixo nos lados)
# e a normal de cada uma. Ordem: +X, -X, +Y, -Y, +Z, -Z.
NORMAIS = np.array([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)], dtype=np.int64)
CANTOS = np.array([
    [(1, 0, 1), (1, 0, 0), (1, 1, 0), (1, 1, 1)],
    [(0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)],
    [(0, 1, 1), (1, 1, 1), (1, 1, 0), (0, 1, 0)],
    [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)],
    [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)],
    [(1, 0, 0), (0, 0, 0), (0, 1, 0), (1, 1, 0)],
], dtype=np.float32)
UV_CANTOS = np.array([(0, 0), (1, 0), (1, 1), (0, 1)], dtype=np.float32)


def _ruido(rng, base, var, forma=(TAM_TILE, TAM_TILE)):
    """Uma imagem 16x16 com a cor base e manchas aleatórias (estilo pixel art)."""
    base = np.asarray(base, dtype=np.float32)
    t = base + rng.uniform(-var, var, forma + (1,)).astype(np.float32) * np.array([1, 1, 1], np.float32)
    return t


def gerar_atlas(semente: int = 7) -> np.ndarray:
    """Atlas RGBA (16 x 16·N_TILES) com as texturas dos blocos desenhadas por código."""
    rng = np.random.default_rng(semente)
    T = TAM_TILE
    tiles = []
    grama = _ruido(rng, (88, 168, 72), 18)
    terra = _ruido(rng, (134, 96, 62), 14)
    lado_grama = terra.copy()
    franja = 4 + rng.integers(0, 3, T)                       # grama descendo pela lateral
    for x in range(T):
        lado_grama[T - franja[x]:, x] = grama[T - franja[x]:, x]
    pedra = _ruido(rng, (128, 128, 134), 16)
    for _ in range(6):                                       # rachaduras
        x, y = rng.integers(0, T, 2)
        pedra[y, x:x + 3] *= 0.7
    tijolo = np.empty((T, T, 3), np.float32)
    tijolo[:] = (168, 74, 58)
    tijolo += rng.uniform(-12, 12, (T, T, 1))
    for y in range(T):
        if y % 4 == 3:
            tijolo[y, :] = (205, 196, 180)                   # argamassa
        else:
            desloc = 0 if (y // 4) % 2 == 0 else 4
            tijolo[y, (np.arange(T) + desloc) % 8 == 7] = (205, 196, 180)
    tronco_topo = _ruido(rng, (176, 136, 88), 8)
    yy, xx = np.mgrid[0:T, 0:T]
    aneis = (np.hypot(xx - 7.5, yy - 7.5).astype(int) % 3 == 0)
    tronco_topo[aneis] *= 0.75
    tronco_lado = _ruido(rng, (112, 78, 46), 10)
    tronco_lado[:, ::3] *= 0.8
    folhas = _ruido(rng, (58, 128, 52), 28)
    folhas[rng.random((T, T)) < 0.12] *= 0.55
    telhado = np.empty((T, T, 3), np.float32)
    telhado[:] = (64, 92, 150)
    telhado[yy % 4 == 0] = (44, 64, 110)
    telhado += rng.uniform(-8, 8, (T, T, 1))
    areia = _ruido(rng, (222, 204, 142), 10)
    tabua = _ruido(rng, (190, 146, 92), 8)
    tabua[yy % 5 == 4] = (120, 84, 50)
    musgo = pedra.copy()
    musgo[rng.random((T, T)) < 0.35] = (84, 136, 70)
    tiles = [grama, lado_grama, terra, pedra, tijolo, tronco_topo, tronco_lado, folhas, telhado, areia,
             tabua, musgo]
    rgb = np.clip(np.concatenate(tiles, axis=1), 0, 255).astype(np.uint8)
    rgba = np.empty((T, T * N_TILES, 4), np.uint8)
    rgba[..., :3] = rgb
    rgba[..., 3] = 255
    return rgba[::-1].copy()          # linha 0 embaixo (convenção do OpenGL)


def _tabela_tiles() -> np.ndarray:
    """tab[tipo, face] = índice do tile (face 0..5 na ordem de NORMAIS)."""
    tab = np.zeros((max(TIPOS) + 1, 6), dtype=np.int64)
    for t, (_, topo, lado, baixo) in TIPOS.items():
        tab[t] = (lado, lado, topo, baixo, lado, lado)
    return tab


TABELA_TILES = _tabela_tiles()


def malha_de_blocos(blocos: np.ndarray, origem=(0, 0, 0), vizinhos: np.ndarray | None = None):
    """Vértices (N, 11) e índices (M,) das faces visíveis de uma grade de blocos.

    ``vizinhos``: a mesma grade com 1 bloco de borda (para saber se a face na divisa entre dois
    pedaços está escondida). Sem ela, tudo fora da grade conta como vazio."""
    X, Y, Z = blocos.shape
    if vizinhos is None:
        vizinhos = np.zeros((X + 2, Y + 2, Z + 2), dtype=blocos.dtype)
        vizinhos[1:-1, 1:-1, 1:-1] = blocos
    solido = blocos > 0
    verts, idx = [], []
    base = 0
    meio = 1.0 / (2 * TAM_TILE * N_TILES)        # meio texel para dentro (evita vazar o tile do lado)
    for f in range(6):
        dx, dy, dz = NORMAIS[f]
        viz = vizinhos[1 + dx:1 + dx + X, 1 + dy:1 + dy + Y, 1 + dz:1 + dz + Z] > 0
        visivel = solido & ~viz
        if f == 3:
            visivel[:, 0, :] = False                 # o fundo do mundo nunca aparece
        xs, ys, zs = np.nonzero(visivel)
        n = len(xs)
        if not n:
            continue
        tipos = blocos[xs, ys, zs]
        pos = np.stack([xs, ys, zs], axis=1).astype(np.float32) + np.asarray(origem, np.float32)
        v = np.empty((n, 4, FLOATS_VERTICE), dtype=np.float32)
        v[:, :, 0:3] = pos[:, None, :] + CANTOS[f][None]
        v[:, :, 3:6] = NORMAIS[f]
        tile = TABELA_TILES[tipos, f].astype(np.float32)
        u0 = tile / N_TILES + meio
        u1 = (tile + 1) / N_TILES - meio
        v[:, :, 6] = u0[:, None] + UV_CANTOS[None, :, 0] * (u1 - u0)[:, None]
        v[:, :, 7] = 0.03 + UV_CANTOS[None, :, 1] * 0.94
        # leve variação de cor por bloco (o mundo não fica "carimbado")
        h = ((xs * 73856093) ^ (ys * 19349663) ^ (zs * 83492791)) % 1000 / 1000.0
        v[:, :, 8:11] = (0.92 + 0.08 * h)[:, None, None]
        verts.append(v.reshape(-1, FLOATS_VERTICE))
        q = base + np.arange(n, dtype=np.uint32)[:, None] * 4
        idx.append((q + np.array([0, 1, 2, 0, 2, 3], dtype=np.uint32)).reshape(-1))
        base += n * 4
    if not verts:
        return np.zeros((0, FLOATS_VERTICE), np.float32), np.zeros(0, np.uint32)
    return np.concatenate(verts), np.concatenate(idx)


def malha_caixa(cor=(1.0, 1.0, 1.0), tile: int = 3):
    """Cubo unitário centrado na base (x, z em [-0.5, 0.5], y em [0, 1]) para objetos instanciados."""
    b = np.ones((1, 1, 1), dtype=np.uint8)
    verts, idx = malha_de_blocos(b, origem=(-0.5, 0, -0.5))
    verts[:, 8:11] = cor
    u0 = tile / N_TILES
    verts[:, 6] = u0 + (verts[:, 6] - verts[:, 6].min()) / max(1e-6, np.ptp(verts[:, 6])) / N_TILES
    return verts, idx


class MundoVoxel:
    """Grade de blocos dividida em pedaços; cada pedaço tem malha e AABB."""

    def __init__(self, blocos: np.ndarray):
        self.blocos = np.ascontiguousarray(blocos, dtype=np.uint8)
        self.X, self.Y, self.Z = self.blocos.shape
        self._borda = np.zeros((self.X + 2, self.Y + 2, self.Z + 2), np.uint8)
        self._borda[1:-1, 1:-1, 1:-1] = self.blocos

    # --- consultas para a jogabilidade -------------------------------------------------------
    def solido(self, x: int, y: int, z: int) -> bool:
        if y < 0:
            return True
        if not (0 <= x < self.X and 0 <= z < self.Z) or y >= self.Y:
            return False
        return self.blocos[x, y, z] > 0

    def altura(self, x: int, z: int) -> int:
        """Primeira altura livre acima do bloco mais alto da coluna (0 se a coluna está vazia)."""
        if not (0 <= x < self.X and 0 <= z < self.Z):
            return 0
        col = np.nonzero(self.blocos[x, :, z])[0]
        return int(col[-1]) + 1 if len(col) else 0

    # --- pedaços --------------------------------------------------------------------------------
    def pedacos(self):
        """Gera (i, j, vértices, índices, aabb_min, aabb_max) de cada pedaço que tem blocos."""
        for i in range(0, self.X, TAM_PEDACO):
            for j in range(0, self.Z, TAM_PEDACO):
                sub = self.blocos[i:i + TAM_PEDACO, :, j:j + TAM_PEDACO]
                if not sub.any():
                    continue
                sx, sz = sub.shape[0], sub.shape[2]
                viz = self._borda[i:i + sx + 2, :, j:j + sz + 2]
                verts, idx = malha_de_blocos(sub, origem=(i, 0, j), vizinhos=viz)
                if not len(idx):
                    continue
                ys = np.nonzero(sub.any(axis=(0, 2)))[0]
                mn = np.array([i, ys[0], j], np.float32)
                mx = np.array([i + sx, ys[-1] + 1, j + sz], np.float32)
                yield i // TAM_PEDACO, j // TAM_PEDACO, verts, idx, mn, mx

    # --- sombras ------------------------------------------------------------------------------
    def caixas_sombra(self, y_minimo: int = 0) -> np.ndarray:
        """Decompõe os blocos em poucas caixas (mínimo, máximo) que projetam sombra.

        Cada coluna é quebrada em trechos sólidos contínuos (y0, y1); colunas vizinhas com o mesmo
        trecho são unidas em retângulos (gulosamente, primeiro em X e depois em Z). Assim um morro
        de 300 colunas vira algumas dezenas de caixas fechadas — que é o que o volume de sombra
        precisa (cada caixa é um sólido fechado)."""
        b = self.blocos > 0
        if y_minimo:
            b = b.copy()
            b[:, :y_minimo, :] = False
        trechos: dict[tuple[int, int], np.ndarray] = {}
        # começo e fim de cada trecho sólido, coluna por coluna (vetorizado no eixo Y)
        pad = np.zeros((self.X, self.Y + 2, self.Z), dtype=np.int8)
        pad[:, 1:-1, :] = b
        dif = np.diff(pad, axis=1)                         # +1 começa, -1 termina
        xs, ys, zs = np.nonzero(dif == 1)
        xe, ye, ze = np.nonzero(dif == -1)
        ordem_i = np.lexsort((ys, zs, xs))
        ordem_f = np.lexsort((ye, ze, xe))
        for x, z, y0, y1 in zip(xs[ordem_i], zs[ordem_i], ys[ordem_i], ye[ordem_f]):
            m = trechos.setdefault((int(y0), int(y1)), np.zeros((self.X, self.Z), bool))
            m[x, z] = True
        caixas = []
        for (y0, y1), m in trechos.items():
            for x0, z0, x1, z1 in _retangulos(m):
                caixas.append((x0, y0, z0, x1, y1, z1))
        return np.array(caixas, dtype=np.float32).reshape(-1, 6)


def _retangulos(m: np.ndarray):
    """Cobre a máscara 2D com retângulos (x0, z0, x1, z1) de forma gulosa."""
    m = m.copy()
    X, Z = m.shape
    for x in range(X):
        linha = m[x]
        if not linha.any():
            continue
        z = 0
        while z < Z:
            if not m[x, z]:
                z += 1
                continue
            z1 = z
            while z1 < Z and m[x, z1]:
                z1 += 1
            x1 = x + 1
            while x1 < X and m[x1, z:z1].all():
                x1 += 1
            m[x:x1, z:z1] = False
            yield x, z, x1, z1
            z = z1
