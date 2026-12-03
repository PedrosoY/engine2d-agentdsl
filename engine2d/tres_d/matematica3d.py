"""Matrizes 4x4 (coordenadas homogêneas em 3D), câmera em perspectiva e o teste de visibilidade
das caixas envolventes contra o frustum.

Convenção: a mesma do 2D — matrizes "linha-maior" do numpy, enviadas ao OpenGL com
transpose=GL_TRUE; um ponto p = (x, y, z, 1) vira p' = M @ p. O eixo Y aponta para cima.

View frustum culling (Assarsson e Möller, 2000):
  1. os seis planos do frustum saem direto das linhas da matriz viewproj (Gribb e Hartmann, 2001);
  2. para cada plano (n, d), com n apontando para DENTRO do frustum, o "vértice positivo" (p) da
     AABB é o canto mais avançado na direção de n e o "vértice negativo" (n) o mais atrasado;
  3. se n·p + d < 0 a caixa está toda fora daquele plano (descartada); se n·nv + d < 0 ela
     cruza o plano; se passa nos seis planos com o vértice negativo, está toda dentro.
O teste roda para milhares de caixas de uma vez (NumPy), sem laço em Python por objeto.
"""
from __future__ import annotations

import math

import numpy as np

FORA, CRUZA, DENTRO = 0, 1, 2


# --- matrizes básicas ----------------------------------------------------------------------------
def identidade() -> np.ndarray:
    return np.eye(4, dtype=np.float32)


def translacao(x: float, y: float, z: float) -> np.ndarray:
    m = np.eye(4, dtype=np.float32)
    m[:3, 3] = (x, y, z)
    return m


def escala(sx: float, sy: float, sz: float) -> np.ndarray:
    return np.diag([sx, sy, sz, 1.0]).astype(np.float32)


def rotacao_y(graus: float) -> np.ndarray:
    t = math.radians(graus)
    c, s = math.cos(t), math.sin(t)
    m = np.eye(4, dtype=np.float32)
    m[0, 0], m[0, 2], m[2, 0], m[2, 2] = c, s, -s, c
    return m


def perspectiva(fov_y_graus: float, aspecto: float, perto: float, longe: float | None = None) -> np.ndarray:
    """Projeção em perspectiva. ``longe=None`` dá o plano de fundo no INFINITO (Everitt e Kilgard,
    2002): é o que permite fechar os volumes de sombra lá longe sem que o plano de recorte os corte."""
    f = 1.0 / math.tan(math.radians(fov_y_graus) / 2)
    m = np.zeros((4, 4), dtype=np.float64)
    m[0, 0] = f / aspecto
    m[1, 1] = f
    m[3, 2] = -1.0
    if longe is None:
        eps = 2.4e-7                        # folga para o arredondamento do float da GPU
        m[2, 2] = eps - 1.0
        m[2, 3] = (eps - 2.0) * perto
    else:
        m[2, 2] = (longe + perto) / (perto - longe)
        m[2, 3] = 2.0 * longe * perto / (perto - longe)
    return m.astype(np.float32)


def olhar_para(olho, alvo, cima=(0.0, 1.0, 0.0)) -> np.ndarray:
    """Matriz de visão: leva o mundo para o espaço da câmera (câmera na origem olhando para -Z)."""
    olho, alvo, cima = (np.asarray(v, dtype=np.float64) for v in (olho, alvo, cima))
    f = alvo - olho
    f /= np.linalg.norm(f)
    s = np.cross(f, cima)
    s /= np.linalg.norm(s)
    u = np.cross(s, f)
    m = np.eye(4)
    m[0, :3], m[1, :3], m[2, :3] = s, u, -f
    m[:3, 3] = (-s @ olho, -u @ olho, f @ olho)
    return m.astype(np.float32)


def aplicar(m: np.ndarray, p) -> np.ndarray:
    """Ponto 3D transformado (com a divisão por w)."""
    v = m @ np.array([p[0], p[1], p[2], 1.0], dtype=np.float32)
    return v[:3] / v[3]


# --- frustum ---------------------------------------------------------------------------------------
def planos_frustum(viewproj: np.ndarray) -> np.ndarray:
    """Os seis planos (a, b, c, d) do frustum, normalizados e com a normal para DENTRO.

    Um ponto do mundo p está dentro quando, para a matriz linha-maior M = proj·view, as coordenadas
    de recorte satisfazem -w <= x, y, z <= w. Cada desigualdade é um plano: esquerdo = linha3 + linha0,
    direito = linha3 - linha0, e assim por diante (Gribb e Hartmann)."""
    m = np.asarray(viewproj, dtype=np.float64)
    l0, l1, l2, l3 = m
    planos = np.array([l3 + l0, l3 - l0,      # esquerdo, direito
                       l3 + l1, l3 - l1,      # baixo, cima
                       l3 + l2, l3 - l2])     # perto, longe
    normas = np.linalg.norm(planos[:, :3], axis=1)
    normas[normas < 1e-12] = 1.0              # plano no infinito (projeção sem fundo): fica inofensivo
    return (planos / normas[:, None]).astype(np.float64)


def _distancias(planos: np.ndarray, minimos, maximos):
    """Distância do centro de cada caixa a cada plano e o "raio" da caixa na direção da normal.

    É a forma centro/extensão do teste dos vértices p e n: com c = centro, e = meia extensão,
    n·p + d = (n·c + d) + |n|·e   e   n·nv + d = (n·c + d) - |n|·e.
    Para N caixas e 6 planos são só dois produtos de matrizes (N, 3) x (3, 6)."""
    minimos = np.asarray(minimos, dtype=np.float64).reshape(-1, 3)
    maximos = np.asarray(maximos, dtype=np.float64).reshape(-1, 3)
    c = (minimos + maximos) * 0.5
    e = (maximos - minimos) * 0.5
    n = planos[:, :3]
    return c @ n.T + planos[:, 3], e @ np.abs(n).T            # (N, 6), (N, 6)


def classificar_aabbs(planos: np.ndarray, minimos: np.ndarray, maximos: np.ndarray) -> np.ndarray:
    """FORA (0), CRUZA (1) ou DENTRO (2) para cada caixa (mínimo, máximo), todas de uma vez.

    planos: (6, 4); minimos/maximos: (N, 3). Regra de Assarsson e Möller: se o vértice positivo (o
    canto mais avançado na direção da normal) está atrás de algum plano, a caixa está fora; se o
    vértice negativo está na frente de todos, está toda dentro; senão, cruza a borda."""
    dist, raio = _distancias(planos, minimos, maximos)
    fora = (dist + raio < 0).any(axis=1)
    dentro = (dist - raio >= 0).all(axis=1)
    res = np.full(len(dist), CRUZA, dtype=np.int8)
    res[dentro] = DENTRO
    res[fora] = FORA
    return res


def aabbs_visiveis(planos: np.ndarray, minimos: np.ndarray, maximos: np.ndarray) -> np.ndarray:
    """Só o teste de rejeição (o vértice positivo): máscara booleana das caixas que podem aparecer.

    Plano a plano (6 produtos matriz x vetor), o que gasta menos memória que montar a tabela (N, 6)."""
    minimos = np.asarray(minimos, dtype=np.float64).reshape(-1, 3)
    maximos = np.asarray(maximos, dtype=np.float64).reshape(-1, 3)
    c = (minimos + maximos) * 0.5
    e = (maximos - minimos) * 0.5
    visivel = np.ones(len(c), dtype=bool)
    for a, b, cc, d in planos:
        dist = c @ np.array((a, b, cc))
        dist += e @ np.array((abs(a), abs(b), abs(cc)))
        dist += d
        visivel &= dist >= 0
    return visivel


def vertice_positivo(normal, minimo, maximo) -> np.ndarray:
    """O canto da caixa mais avançado na direção da normal (versão didática, uma caixa)."""
    return np.where(np.asarray(normal) >= 0, maximo, minimo)


def cantos_frustum(viewproj: np.ndarray) -> np.ndarray:
    """Os 8 cantos do frustum no mundo (para desenhar o frustum congelado na tela)."""
    inv = np.linalg.inv(np.asarray(viewproj, dtype=np.float64))
    cantos = []
    for z in (-1, 1):
        for y in (-1, 1):
            for x in (-1, 1):
                v = inv @ np.array([x, y, z, 1.0])
                cantos.append(v[:3] / v[3])
    return np.array(cantos, dtype=np.float32)
