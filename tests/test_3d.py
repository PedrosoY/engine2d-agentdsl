"""Testes do modo 3D: matrizes, frustum culling por AABB, malhas de blocos, volumes de sombra e
(com GPU) as imagens geradas pelo renderizador."""
import itertools
import math
from collections import Counter

import numpy as np
import pytest

from engine2d.tres_d import matematica3d as M3
from engine2d.tres_d.gerador import gerar_ilha
from engine2d.tres_d.sombras3d import ARESTAS_CUBO, volumes_de_sombra
from engine2d.tres_d.voxels import MundoVoxel, malha_de_blocos


def camera_padrao():
    return M3.perspectiva(60, 16 / 9, 0.5, 100) @ M3.olhar_para((0, 0, 10), (0, 0, 0))


# --- matrizes ---------------------------------------------------------------------------------------
def test_perspectiva_leva_perto_e_longe_para_menos_um_e_um():
    p = M3.perspectiva(60, 1.5, 0.5, 100)
    assert np.isclose(M3.aplicar(p, (0, 0, -0.5))[2], -1, atol=1e-5)
    assert np.isclose(M3.aplicar(p, (0, 0, -100))[2], 1, atol=1e-4)


def test_perspectiva_infinita_nunca_corta_o_fundo():
    p = M3.perspectiva(60, 1.5, 0.5, None)
    for z in (-10, -1e4, -1e7):
        assert M3.aplicar(p, (0, 0, z))[2] < 1.0
    # ponto no infinito (w = 0), como os vértices empurrados dos volumes de sombra
    v = p @ np.array([0.3, 0.2, -1.0, 0.0], np.float32)
    assert v[2] / v[3] <= 1.0


def test_olhar_para_poe_o_alvo_na_frente_da_camera():
    v = M3.olhar_para((3, 4, 5), (1, 2, 0))
    alvo = v @ np.array([1, 2, 0, 1.0])
    assert np.allclose(alvo[:2], 0, atol=1e-5) and alvo[2] < 0


# --- frustum culling --------------------------------------------------------------------------------
def test_planos_do_frustum_apontam_para_dentro():
    pl = M3.planos_frustum(camera_padrao())
    dentro = np.array([0, 0, 0, 1.0])
    atras = np.array([0, 0, 20, 1.0])
    assert (pl @ dentro > 0).all()
    assert (pl @ atras < 0).any()
    assert np.allclose(np.linalg.norm(pl[:, :3], axis=1), 1)


def test_classificar_fora_cruza_dentro():
    pl = M3.planos_frustum(camera_padrao())
    mn = np.array([[-1, -1, -1], [-1, -1, 15], [-1, -1, 8.5], [200, 0, 0]], float)
    mx = mn + 2
    assert list(M3.classificar_aabbs(pl, mn, mx)) == [M3.DENTRO, M3.FORA, M3.CRUZA, M3.FORA]


def test_vertice_positivo_igual_aos_oito_cantos():
    """O teste do vértice p (Assarsson e Möller) dá o mesmo resultado que testar os 8 cantos."""
    pl = M3.planos_frustum(camera_padrao())
    rng = np.random.default_rng(0)
    c = rng.uniform(-60, 60, (3000, 3))
    t = rng.uniform(0.1, 8, (3000, 3))
    mn, mx = c - t, c + t
    cantos = np.array([np.where(np.array(b, bool), mx, mn) for b in itertools.product((0, 1), repeat=3)])
    dist = np.einsum("kni,pi->knp", cantos, pl[:, :3]) + pl[:, 3]          # (8, N, 6)
    fora_bruto = (dist < 0).all(axis=0).any(axis=1)                       # todos os cantos atrás de um plano
    dentro_bruto = (dist >= 0).all(axis=(0, 2))
    assert np.array_equal(M3.aabbs_visiveis(pl, mn, mx), ~fora_bruto)
    cls = M3.classificar_aabbs(pl, mn, mx)
    assert np.array_equal(cls == M3.FORA, fora_bruto)
    assert np.array_equal(cls == M3.DENTRO, dentro_bruto)
    assert 0 < (cls == M3.CRUZA).sum() < len(cls)


# --- malhas de blocos ---------------------------------------------------------------------------------
def test_bloco_sozinho_tem_seis_faces_e_vizinhos_escondem_a_face_comum():
    b = np.zeros((3, 2, 3), np.uint8)
    b[1, 0, 1] = 1
    v, i = malha_de_blocos(b)
    assert len(i) == 5 * 6                   # a face de baixo do fundo do mundo não aparece
    b[1, 1, 1] = 3                           # um bloco em cima: some o topo de um e o fundo do outro
    v, i = malha_de_blocos(b)
    assert len(i) == (5 + 5 - 1) * 6
    assert len(v) == len(i) // 6 * 4


def test_faces_escondidas_entre_pedacos_diferentes():
    b = np.zeros((32, 2, 16), np.uint8)
    b[15, 0, 3] = b[16, 0, 3] = 1             # um bloco em cada pedaço, lado a lado
    mundo = MundoVoxel(b)
    faces = sum(len(i) // 6 for *_, i, _mn, _mx in mundo.pedacos())
    assert faces == 2 * 5 - 2
    # a AABB de cada pedaço envolve o bloco dele
    for _, _, v, _, mn, mx in mundo.pedacos():
        assert (v[:, :3] >= mn - 1e-6).all() and (v[:, :3] <= mx + 1e-6).all()


def test_normais_da_malha_apontam_para_fora():
    b = np.ones((1, 1, 1), np.uint8)
    v, i = malha_de_blocos(np.pad(b, ((0, 0), (1, 0), (0, 0))))
    tri = v[i.reshape(-1, 3), :3]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normal = v[i.reshape(-1, 3)[:, 0], 3:6]
    assert (np.einsum("ij,ij->i", n, normal) > 0).all()       # sentido anti-horário visto de fora


def test_caixas_de_sombra_cobrem_os_blocos_sem_sobrepor():
    mundo, _ = gerar_ilha(32, semente=2)
    cx = mundo.caixas_sombra()
    cobertura = np.zeros(mundo.blocos.shape, np.int32)
    for x0, y0, z0, x1, y1, z1 in cx.astype(int):
        cobertura[x0:x1, y0:y1, z0:z1] += 1
    assert np.array_equal(cobertura, (mundo.blocos > 0).astype(np.int32))
    assert len(cx) < (mundo.blocos > 0).sum() / 10                    # bem menos caixas que blocos


# --- volumes de sombra --------------------------------------------------------------------------------
def test_cubo_tem_doze_arestas_cada_uma_entre_duas_faces():
    assert len(ARESTAS_CUBO) == 12
    assert all(a != b for _, _, a, b in ARESTAS_CUBO)


def test_sol_a_pino_gera_quatro_laterais_e_a_tampa_de_cima():
    tri = volumes_de_sombra(np.array([[0, 1, 0]]), np.array([[1, 2, 1]]), (0, 1, 0, 0))
    assert len(tri) // 3 == 4 * 2 + 2
    lado = volumes_de_sombra(np.array([[0, 1, 0]]), np.array([[1, 2, 1]]), (0, 1, 0, 0), tampas=False)
    assert len(lado) // 3 == 8
    assert (lado[:, 3] == 0).sum() == 4 * 3          # metade dos vértices das laterais vai ao infinito


@pytest.mark.parametrize("luz", [(3, 5, 2, 1), (-4, 0.5, 0.5, 1), (0.4, 0.8, -0.3, 0)])
def test_volume_z_fail_e_fechado_e_orientado(luz):
    """Cada aresta (a → b) do volume aparece uma vez e a aresta inversa (b → a) também: o volume é
    fechado e as faces estão todas viradas para fora — condição para a contagem no stencil dar certo."""
    tri = volumes_de_sombra(np.array([[0, 0, 0]]), np.array([[1, 2, 1]]), luz)
    pontos = [tuple(np.round(p, 5)) for p in tri]
    if luz[3] == 0:     # luz direcional: todos os pontos no infinito são o mesmo ponto
        pontos = [p if p[3] else (0, 0, 0, 0) for p in pontos]
    arestas = Counter()
    for k in range(0, len(pontos), 3):
        a, b, c = pontos[k:k + 3]
        if len({a, b, c}) < 3:
            continue                                   # triângulo degenerado (cai no ponto do infinito)
        for p, q in ((a, b), (b, c), (c, a)):
            arestas[(p, q)] += 1
    for (p, q), n in arestas.items():
        assert n == 1 and arestas[(q, p)] == 1, (p, q)


def test_segmento_cruza_caixas():
    from engine2d.tres_d.renderizador3d import segmento_cruza_caixas
    mn, mx = np.array([[2.0, -1, -1], [10, 10, 10]]), np.array([[3.0, 1, 1], [11, 11, 11]])
    r = segmento_cruza_caixas(np.zeros(3), np.array([5.0, 0, 0]), mn, mx)
    assert list(r) == [True, False]
    assert not segmento_cruza_caixas(np.zeros(3), np.array([1.0, 0, 0]), mn, mx).any()   # para antes


# --- jogabilidade do demo -------------------------------------------------------------------------------
def test_personagem_cai_pousa_e_sobe_degrau():
    import demo_3d
    b = np.zeros((8, 6, 8), np.uint8)
    b[:, 0:2, :] = 1
    b[5:, 2, :] = 1                                   # degrau de 1 bloco
    mundo = MundoVoxel(b)
    c = demo_3d.Corpo(mundo, 2.5, 4.0, 4.5, 0)
    for _ in range(60):
        c.mover(0, 0, 1 / 60)
    assert c.no_chao and math.isclose(c.p[1], 2.0)
    for _ in range(35):
        c.mover(0.1, 0, 1 / 60)
    for _ in range(10):
        c.mover(0, 0, 1 / 60)
    assert 5.5 < c.p[0] < 7 and math.isclose(c.p[1], 3.0) and c.no_chao   # subiu o degrau
    b2 = b.copy()
    b2[6:, 3:5, :] = 1                                 # parede de 2 blocos: não sobe sozinho
    c2 = demo_3d.Corpo(MundoVoxel(b2), 5.5, 3.0, 4.5, 0)
    c2.mover(0, 0, 1 / 60)
    c2.no_chao = True
    for _ in range(30):
        c2.mover(0.1, 0, 1 / 60)
    assert c2.p[0] < 6 - demo_3d.RAIO + 1e-6


def test_ilha_do_demo_tem_torre_casas_e_lugares_livres():
    mundo, info = gerar_ilha(64, semente=4)
    assert info["torre"] is not None and info["casas"] and len(info["livres"]) >= 300
    x, y, z = info["torre"]
    assert mundo.solido(int(x), int(y) - 1, int(z))          # dá para ficar em pé no topo da torre
    for px, py, pz in info["livres"][:50]:
        assert mundo.solido(int(px), int(py) - 1, int(pz)) and not mundo.solido(int(px), int(py), int(pz))


# --- com GPU ------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def janela():
    from engine2d.tres_d.janela3d import Janela3D
    j = Janela3D(320, 240, visivel=False, vsync=False)
    yield j
    j.encerrar()


def _cena_caixa_flutuante(j):
    """Chão de blocos (topo em y = 3) e uma caixa flutuando em y 6..7; sol inclinado (+x, +y)."""
    r = j.renderizador
    b = np.zeros((24, 5, 24), np.uint8)
    b[:, 0:3, :] = 1
    for m in r.malhas:
        m.liberar()
    r.malhas, r._aabb_malhas = [], None
    r.carregar_mundo(MundoVoxel(b))
    r.definir_objetos([(12, 6, 12)], [(4, 1, 4)])
    r.caixas_sombra = np.array([[10, 6, 10, 14, 7, 14]], np.float32)
    r.sol = {"direcao": (1, 1, 0), "cor": (1, 1, 1), "sombras": True}
    r.luzes = []
    r.ambiente = (0.3, 0.3, 0.3)
    r.neblina = (500, 600)
    r.culling = True
    return r


def _pixel(j, ponto):
    vp = j.camera.view_proj()
    v = vp @ np.array([*ponto, 1.0])
    x = int((v[0] / v[3] + 1) / 2 * j.largura)
    y = int((1 - (v[1] / v[3] + 1) / 2) * j.altura)
    return j.ler_pixels()[y, x].astype(float).mean()


def _desenhar(j, modo):
    j.renderizador.modo_sombra = modo
    j.renderizador.desenhar(j.camera)
    return j.ler_pixels().copy()


@pytest.mark.gpu
def test_stencil_tem_oito_bits(janela):
    assert janela.bits_stencil >= 8


@pytest.mark.gpu
def test_sombra_aparece_onde_a_caixa_tapa_o_sol(janela):
    j = janela
    _cena_caixa_flutuante(j)
    cam = j.camera
    cam.alvo, cam.distancia, cam.yaw, cam.pitch = np.array([8.0, 3.0, 9.0]), 22.0, -90.0, 40.0
    resultados = {}
    for modo in ("nenhuma", "zpass", "zfail", "auto"):
        _desenhar(j, modo)
        resultados[modo] = (_pixel(j, (7.5, 3.0, 12.0)), _pixel(j, (7.5, 3.0, 4.0)))
    sem_sombra, _ = resultados["nenhuma"]
    for modo in ("zpass", "zfail", "auto"):
        na_sombra, no_sol = resultados[modo]
        assert na_sombra < 0.7 * no_sol, modo
        assert na_sombra < 0.7 * sem_sombra, modo
    assert j.renderizador.stats.luzes_zfail == 0       # câmera no sol: o modo auto escolheu z-pass


@pytest.mark.gpu
def test_camera_dentro_da_sombra_so_o_z_fail_acerta(janela):
    """Com a câmera dentro do volume de sombra, o z-pass inverte a contagem (o defeito que o z-fail de
    Carmack resolve); o modo auto percebe e troca para z-fail."""
    j = janela
    r = _cena_caixa_flutuante(j)
    cam = j.camera
    cam.alvo, cam.distancia, cam.yaw, cam.pitch = np.array([7.0, 3.0, 12.0]), 3.0, 90.0, 30.0
    olho = cam.olho()
    assert 3 < olho[1] < 6
    sem = _desenhar(j, "nenhuma")
    zfail = _desenhar(j, "zfail")
    zpass = _desenhar(j, "zpass")
    auto = _desenhar(j, "auto")
    assert r.stats.luzes_zfail == 1
    h, w = sem.shape[:2]
    centro = (slice(h // 2 - 4, h // 2 + 4), slice(w // 2 - 4, w // 2 + 4))
    assert zfail[centro].mean() < 0.7 * sem[centro].mean()          # chão na sombra: escuro
    assert zpass[centro].mean() > 0.9 * sem[centro].mean()          # z-pass errou: ficou claro
    assert np.array_equal(auto, zfail)


@pytest.mark.gpu
def test_culling_descarta_pedacos_sem_mudar_a_imagem(janela):
    j = janela
    r = j.renderizador
    mundo, _ = gerar_ilha(64, semente=4)
    r.carregar_mundo(mundo)
    r.definir_objetos(np.zeros((0, 3)), np.zeros((0, 3)))
    r.sol = {"direcao": (0.5, 0.8, 0.3), "cor": (1, 1, 1), "sombras": True}
    r.neblina = (70, 150)
    cam = j.camera
    cam.alvo, cam.distancia, cam.yaw, cam.pitch = np.array([8.0, 12.0, 8.0]), 12.0, 225.0, 30.0
    imagens = {}
    for cull in (False, True):
        r.culling = cull
        imagens[cull] = _desenhar(j, "zfail")
        desenhados = r.stats.pedacos_desenhados
    assert desenhados < r.stats.pedacos_total
    assert np.array_equal(imagens[False], imagens[True])


@pytest.mark.gpu
def test_demo_pega_as_doze_pocoes_e_vence():
    """Por último no arquivo: o Jogo abre a sua própria janela (troca o contexto OpenGL)."""
    import demo_3d

    class SemTeclas:
        def __getitem__(self, k):
            return False

    jogo = demo_3d.Jogo(visivel=False)
    jogo.fps = jogo.ms_quadro = 0.0
    assert len(jogo.pocoes) == 12
    for p in list(jogo.pocoes):
        jogo.jogador.p = np.array(p, float)
        jogo.atualizar(1 / 60, SemTeclas(), [])
        jogo.desenhar(apresentar=False)
    assert jogo.pegas == 12 and jogo.venceu
    assert jogo.r.stats.billboards_desenhados >= 1
