"""Geometria dos volumes de sombra (shadow volumes) de caixas, calculada na CPU com NumPy.

Crow (1977): a sombra de um objeto é o volume do espaço que fica "atrás" dele visto da luz. Esse
volume é fechado por três partes:
  * as faces LATERAIS, que saem das arestas de silhueta (aresta entre uma face virada para a luz e
    uma face de costas) e vão até o infinito, no sentido oposto ao da luz;
  * a TAMPA DA FRENTE: as faces viradas para a luz;
  * a TAMPA DE TRÁS: as faces de costas para a luz, projetadas no infinito.

Os vértices saem com w = 1 (ponto normal) ou w = 0 (vai ser empurrado para o infinito pelo vertex
shader: p - luz, um ponto no infinito na direção oposta à luz). Com a projeção sem plano de fundo
(``perspectiva(longe=None)``), esses pontos nunca são cortados — é a técnica "robusta" de Everitt e
Kilgard (2002), necessária para o método z-fail (Carmack, 2000).

Cada caixa (AABB) é um sólido fechado, então cada aresta de silhueta tem sempre um lado iluminado e
outro não, e os volumes de caixas diferentes se somam sem problema no stencil.
"""
from __future__ import annotations

import numpy as np

from .voxels import CANTOS, NORMAIS

# Cubo unitário: 8 cantos (índice = 4x + 2y + z), as 6 faces como índices dos cantos (anti-horário
# visto de fora) e as 12 arestas (v0, v1, face onde v0→v1 segue o sentido anti-horário, a outra face).
CANTOS_CUBO = np.array([(x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)], dtype=np.float32)
FACES_CUBO = np.array([[int(4 * c[0] + 2 * c[1] + c[2]) for c in face] for face in CANTOS], dtype=np.int64)
NORMAIS_CUBO = NORMAIS.astype(np.float32)


def _arestas():
    direcionadas = {}
    for f, face in enumerate(FACES_CUBO):
        for k in range(4):
            direcionadas[(int(face[k]), int(face[(k + 1) % 4]))] = f
    arestas = []
    for (a, b), fa in direcionadas.items():
        if a < b:
            arestas.append((a, b, fa, direcionadas[(b, a)]))
    return np.array(arestas, dtype=np.int64)


ARESTAS_CUBO = _arestas()          # (12, 4)


def faces_iluminadas(minimos: np.ndarray, maximos: np.ndarray, luz) -> np.ndarray:
    """(K, 6) booleano: a face está virada para a luz?  luz = (x, y, z, w); w = 0 é luz direcional
    (x, y, z apontando PARA a luz, como o sol), w = 1 é luz pontual na posição (x, y, z)."""
    lx, ly, lz, lw = (float(v) for v in luz)
    if lw == 0.0:
        d = NORMAIS_CUBO @ np.array([lx, ly, lz], np.float32)
        return np.broadcast_to(d > 0, (len(minimos), 6)).copy()
    # luz pontual: compara com o centro de cada face
    centro = (minimos + maximos) / 2
    meia = (maximos - minimos) / 2
    centros_faces = centro[:, None, :] + NORMAIS_CUBO[None] * meia[:, None, :]
    para_luz = np.array([lx, ly, lz], np.float32) - centros_faces
    return np.einsum("kfi,fi->kf", para_luz, NORMAIS_CUBO) > 0


def volumes_de_sombra(minimos: np.ndarray, maximos: np.ndarray, luz, tampas: bool = True) -> np.ndarray:
    """Triângulos (T·3, 4) dos volumes de sombra de K caixas, prontos para o vertex shader.

    ``tampas=False`` gera só as laterais (basta para o método z-pass de Heidmann)."""
    minimos = np.asarray(minimos, np.float32).reshape(-1, 3)
    maximos = np.asarray(maximos, np.float32).reshape(-1, 3)
    k = len(minimos)
    if not k:
        return np.zeros((0, 4), np.float32)
    cantos = minimos[:, None, :] + CANTOS_CUBO[None] * (maximos - minimos)[:, None, :]   # (K, 8, 3)
    acesa = faces_iluminadas(minimos, maximos, luz)                                       # (K, 6)
    lw_zero = float(luz[3]) == 0.0
    partes = []

    # --- laterais: arestas de silhueta (um lado aceso, o outro não) -----------------------------
    v0, v1, fa, fb = ARESTAS_CUBO.T
    sil = acesa[:, fa] != acesa[:, fb]                                  # (K, 12)
    caixa, aresta = np.nonzero(sil)
    if len(caixa):
        a = cantos[caixa, v0[aresta]]
        b = cantos[caixa, v1[aresta]]
        inverter = ~acesa[caixa, fa[aresta]]          # a aresta tem que seguir a face ACESA
        a2 = np.where(inverter[:, None], b, a)
        b2 = np.where(inverter[:, None], a, b)
        q = np.empty((len(caixa), 6, 4), np.float32)
        # quadrilátero (b, a, a∞, b∞) => normal para fora do volume
        q[:, 0, :3], q[:, 1, :3], q[:, 2, :3] = b2, a2, a2
        q[:, 3, :3], q[:, 4, :3], q[:, 5, :3] = b2, a2, b2
        q[:, :, 3] = (1, 1, 0, 1, 0, 0)
        partes.append(q.reshape(-1, 4))

    if tampas:
        tri = np.array([0, 1, 2, 0, 2, 3])
        caixa, face = np.nonzero(acesa)                                  # tampa da frente
        if len(caixa):
            idx = FACES_CUBO[face][:, tri]                               # (n, 6)
            t = np.empty((len(caixa), 6, 4), np.float32)
            t[:, :, :3] = cantos[caixa[:, None], idx]
            t[:, :, 3] = 1.0
            partes.append(t.reshape(-1, 4))
        if not lw_zero:            # luz direcional: a tampa de trás vira um ponto só (pode pular)
            caixa, face = np.nonzero(~acesa)                             # tampa de trás, no infinito
            if len(caixa):
                idx = FACES_CUBO[face][:, tri]
                t = np.empty((len(caixa), 6, 4), np.float32)
                t[:, :, :3] = cantos[caixa[:, None], idx]
                t[:, :, 3] = 0.0
                partes.append(t.reshape(-1, 4))
    if not partes:
        return np.zeros((0, 4), np.float32)
    return np.concatenate(partes)


def caixas_alcance_sol(minimos, maximos, direcao_luz, chao: float = 0.0):
    """AABB de toda a região que a sombra de cada caixa pode escurecer, para luz direcional.

    A sombra de uma caixa só aparece entre ela e o chão; a caixa "esticada" até onde o raio de luz
    que passa pelo seu topo encontra o chão é a AABB do volume útil. Testar essas caixas contra o
    frustum descarta os volumes que não podem tocar em nada visível."""
    lx, ly, lz = (float(v) for v in direcao_luz[:3])
    if ly <= 1e-4:
        return minimos, maximos
    t = (maximos[:, 1] - chao) / ly
    desloc = np.stack([-lx * t, -(maximos[:, 1] - chao), -lz * t], axis=1)
    mn = np.minimum(minimos, minimos + np.minimum(desloc, 0))
    mx = np.maximum(maximos, maximos + np.maximum(desloc, 0))
    mn[:, 1] = np.minimum(minimos[:, 1], chao)
    return mn, mx
