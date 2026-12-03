"""Testes de estresse do modo 3D: frustum culling por AABB, volumes de sombra e billboards.

    python benchmark_3d.py                 → todos os testes (alguns minutos)
    python benchmark_3d.py --parte culling --parte sombras
    python benchmark_3d.py --rapido        → menos quadros por medida (para conferir que roda)

Saídas em resultados/:
    3d_aabb.csv / 3d_aabb.png                custo na CPU do teste das AABBs (vetorizado x laço)
    3d_culling.csv / 3d_culling.png          mundos de 4 a 1024 pedaços, com e sem culling
    3d_memoria.png                           memória (processo e GPU) pelo tamanho do mundo
    3d_sombras.csv / 3d_sombras.png          caixas fazendo sombra: z-fail x z-pass x sem sombra
    3d_luzes.csv / 3d_luzes.png              lâmpadas com sombra (noite), z-fail x z-pass
    3d_billboards.csv / 3d_billboards.png    personagens em billboard
    3d_tempo_quadro.csv / 3d_tempo_quadro.png  distribuição do tempo de quadro no demo (percentis)
    3d_ambiente.txt                          máquina, GPU e versões

Cada medida: janela 1280x720 escondida, sem vsync, 15 quadros de aquecimento e N quadros medidos
com glFinish (o tempo inclui a GPU terminar o quadro).
"""
from __future__ import annotations

import argparse
import csv
import math
import platform
import sys
import time
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))

from OpenGL import GL  # noqa: E402

from engine2d.tres_d import matematica3d as M3  # noqa: E402
from engine2d.tres_d.gerador import gerar_ilha  # noqa: E402
from engine2d.tres_d.voxels import MundoVoxel  # noqa: E402

SAIDA = RAIZ / "resultados"
W, H = 1280, 720
QUADROS = 90


def memoria_processo_mb() -> float:
    try:
        import psutil
        return psutil.Process().memory_info().rss / 2 ** 20
    except ImportError:
        return float("nan")


def salvar_csv(nome, linhas):
    SAIDA.mkdir(exist_ok=True)
    with open(SAIDA / nome, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]))
        w.writeheader()
        w.writerows(linhas)
    print("   ->", SAIDA / nome, flush=True)


def plt_():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def linha_60fps(ax, x):
    ax.axhline(16.7, color="gray", ls="--", lw=1)
    ax.text(x, 17.3, "60 FPS", ha="right", color="gray", fontsize=8)


class Medidor:
    """Uma janela escondida reaproveitada por todas as medidas (criar contexto é caro)."""

    def __init__(self):
        from engine2d.textura import Textura
        from engine2d.tres_d.janela3d import Janela3D
        self.j = Janela3D(W, H, visivel=False, vsync=False)
        self.r = self.j.renderizador
        self.cam = self.j.camera
        tilemap = RAIZ / "assets/kenney_tiny_dungeon/Tilemap/tilemap_packed.png"
        self.r.textura_billboards = Textura.de_arquivo(tilemap, filtro_suave=False)

    def limpar(self):
        r = self.r
        for m in r.malhas:
            m.liberar()
        r.malhas, r._aabb_malhas = [], None
        r.definir_objetos(np.zeros((0, 3)), np.zeros((0, 3)))
        r.billboards = None
        r.caixas_sombra = np.zeros((0, 6), np.float32)
        r.caixas_sombra_dinamicas = np.zeros((0, 6), np.float32)
        r.luzes = []
        r.sol = {"direcao": (0.55, 0.75, 0.3), "cor": (1, 0.95, 0.85), "sombras": True}
        r.culling, r.culling_volumes, r.modo_sombra = True, True, "zfail"
        r.frustum_congelado = None

    def medir(self, quadros=QUADROS, girar=0.0):
        """ms por quadro (média), além do percentil 95 e da lista de tempos."""
        r, cam = self.r, self.cam
        for _ in range(15):
            r.desenhar(cam)
            self.j.apresentar()
        GL.glFinish()
        tempos = []
        for _ in range(quadros):
            t = time.perf_counter()
            cam.yaw += girar
            r.desenhar(cam)
            self.j.apresentar()
            GL.glFinish()
            tempos.append((time.perf_counter() - t) * 1000)
        return float(np.mean(tempos)), float(np.percentile(tempos, 95)), tempos


# --- 1. custo do teste das AABBs ------------------------------------------------------------------------
def teste_aabb(rapido):
    print("[aabb] custo do teste de visibilidade na CPU", flush=True)
    cam_vp = M3.perspectiva(40, W / H, 0.1, 160) @ M3.olhar_para((0, 30, 40), (0, 0, 0))
    planos = M3.planos_frustum(cam_vp)
    rng = np.random.default_rng(1)
    linhas = []
    for n in [100, 1_000, 10_000, 100_000, 1_000_000]:
        c = rng.uniform(-500, 500, (n, 3))
        mn, mx = c - 1, c + 1
        rep = 3 if n <= 100_000 else 1
        t = time.perf_counter()
        for _ in range(rep):
            vis = M3.aabbs_visiveis(planos, mn, mx)
        vet = (time.perf_counter() - t) / rep * 1000
        t = time.perf_counter()
        for _ in range(rep):
            cls = M3.classificar_aabbs(planos, mn, mx)
        vet3 = (time.perf_counter() - t) / rep * 1000
        assert np.array_equal(vis, cls != M3.FORA)
        laco = float("nan")
        if n <= (10_000 if rapido else 100_000):
            # o mesmo teste (vértice positivo) caixa por caixa, em Python puro
            pl = [tuple(p) for p in planos.tolist()]
            t = time.perf_counter()
            res = []
            for a, b in zip(mn.tolist(), mx.tolist()):
                ok = True
                for (px, py, pz, d) in pl:
                    if (px * (b[0] if px >= 0 else a[0]) + py * (b[1] if py >= 0 else a[1])
                            + pz * (b[2] if pz >= 0 else a[2]) + d) < 0:
                        ok = False
                        break
                res.append(ok)
            laco = (time.perf_counter() - t) * 1000
            assert np.array_equal(np.array(res), vis)
        linhas.append({"caixas": n, "ms_vetorizado": round(vet, 4), "ms_classificar_3_estados": round(vet3, 4),
                       "ms_laco_python": round(laco, 3), "visiveis": int(vis.sum())})
        print("  ", linhas[-1], flush=True)
    salvar_csv("3d_aabb.csv", linhas)
    plt = plt_()
    fig, ax = plt.subplots(figsize=(6, 3.4), dpi=150)
    ns = [l["caixas"] for l in linhas]
    ax.loglog(ns, [l["ms_vetorizado"] for l in linhas], "o-", label="NumPy (vértice p, rejeição)")
    ax.loglog(ns, [l["ms_classificar_3_estados"] for l in linhas], "^-", label="NumPy (fora/cruza/dentro)")
    lp = [(l["caixas"], l["ms_laco_python"]) for l in linhas if not math.isnan(l["ms_laco_python"])]
    ax.loglog(*zip(*lp), "s--", label="laço em Python")
    ax.axhline(16.7, color="gray", ls="--", lw=1)
    ax.set_xlabel("caixas (AABB) testadas")
    ax.set_ylabel("tempo na CPU (ms)")
    ax.set_title("Custo do teste AABB x frustum")
    ax.grid(alpha=0.3, which="both")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(SAIDA / "3d_aabb.png")


# --- 2. frustum culling em mundos grandes -------------------------------------------------------------------
def teste_culling(m: Medidor, rapido):
    print("[culling] mundos de tamanho crescente", flush=True)
    tamanhos = [32, 64, 128, 256] if rapido else [32, 64, 128, 256, 512]
    linhas = []
    for s in tamanhos:
        m.limpar()
        mem0 = memoria_processo_mb()
        t = time.perf_counter()
        mundo, info = gerar_ilha(s, semente=5, ilhas=max(1, (s // 64) ** 2), max_livres=s * s)
        m.r.carregar_mundo(mundo)
        # objetos instanciados (caixotes) e personagens espalhados por toda a ilha
        rng = np.random.default_rng(2)
        livres = np.array(info["livres"] * max(1, (s * s // 16) // max(1, len(info["livres"]))), np.float32)
        n_obj = min(len(livres), s * s // 16)
        obj = livres[rng.choice(len(livres), n_obj, replace=False)] if n_obj else np.zeros((0, 3))
        m.r.definir_objetos(obj + rng.uniform(-0.3, 0.3, obj.shape) * (1, 0, 1), np.full((len(obj), 3), 0.8))
        n_bill = s * s // 64
        pos = livres[rng.choice(len(livres), n_bill)] + rng.uniform(-0.4, 0.4, (n_bill, 3)) * (1, 0, 1)
        uv = np.tile([0.0, 0.0, 1 / 12, 1 / 11], (n_bill, 1))
        m.r.definir_billboards(pos, np.ones((n_bill, 2)), uv)
        m.r.modo_sombra = "nenhuma"
        montagem = time.perf_counter() - t
        cam = m.cam
        cam.alvo = np.array([s / 2, 14.0, s / 2])
        cam.distancia, cam.pitch, cam.yaw, cam.longe = 30.0, 35.0, 45.0, 160.0
        res = {}
        for cull in (False, True):
            m.r.culling = cull
            ms, p95, _ = m.medir(QUADROS // (3 if rapido else 1), girar=4.0)
            st = m.r.stats
            res[cull] = (ms, p95, st.pedacos_desenhados, st.objetos_desenhados, st.billboards_desenhados,
                         st.triangulos, st.ms_culling)
        st = m.r.stats
        tri_total = sum(x.n_indices // 3 for x in m.r.malhas) + len(obj) * 12 + n_bill * 2
        linhas.append({
            "lado": s, "pedacos": st.pedacos_total, "objetos": len(obj), "billboards": n_bill,
            "triangulos_mundo": tri_total,
            "ms_sem_culling": round(res[False][0], 2), "p95_sem_culling": round(res[False][1], 2),
            "ms_com_culling": round(res[True][0], 2), "p95_com_culling": round(res[True][1], 2),
            "fps_sem_culling": round(1000 / res[False][0], 1), "fps_com_culling": round(1000 / res[True][0], 1),
            "pedacos_desenhados": res[True][2], "objetos_desenhados": res[True][3],
            "billboards_desenhados": res[True][4], "triangulos_desenhados": res[True][5],
            "descartados_pct": round(100 * (1 - res[True][5] / max(1, res[False][5])), 1),
            "ms_cpu_culling": round(res[True][6], 3),
            "vram_mb": round(m.r.bytes_vram / 2 ** 20, 2),
            "ram_processo_mb": round(memoria_processo_mb(), 1),
            "ram_acrescimo_mb": round(memoria_processo_mb() - mem0, 1),
            "s_montagem": round(montagem, 2),
        })
        print("  ", linhas[-1], flush=True)
    salvar_csv("3d_culling.csv", linhas)
    plt = plt_()
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.4), dpi=150)
    x = [l["pedacos"] for l in linhas]
    a1.plot(x, [l["ms_sem_culling"] for l in linhas], "o-", label="sem culling")
    a1.plot(x, [l["ms_com_culling"] for l in linhas], "s-", label="com culling (AABB)")
    linha_60fps(a1, x[-1])
    a1.set_xscale("log", base=2)
    a1.set_xlabel("pedaços do mundo (16x16 colunas)")
    a1.set_ylabel("tempo por quadro (ms)")
    a1.set_title("Tempo de quadro")
    a1.grid(alpha=0.3)
    a1.legend(fontsize=8)
    a2.bar(range(len(x)), [l["descartados_pct"] for l in linhas], color="#4c9f70")
    a2.set_xticks(range(len(x)), [str(v) for v in x])
    a2.set_xlabel("pedaços do mundo")
    a2.set_ylabel("triângulos descartados (%)")
    a2.set_title("Geometria eliminada pelo culling")
    a2.set_ylim(0, 100)
    a2.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(SAIDA / "3d_culling.png")

    fig, ax = plt.subplots(figsize=(6, 3.4), dpi=150)
    ax.plot(x, [l["ram_processo_mb"] for l in linhas], "o-", label="RAM do processo (MB)")
    ax.plot(x, [l["vram_mb"] for l in linhas], "s-", label="buffers + texturas na GPU (MB)")
    ax.set_xscale("log", base=2)
    ax.set_xlabel("pedaços do mundo")
    ax.set_ylabel("memória (MB)")
    ax.set_title("Memória pelo tamanho do mundo")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(SAIDA / "3d_memoria.png")


def mundo_plano(lado=96):
    b = np.zeros((lado, 8, lado), np.uint8)
    b[:, 0:2, :] = 2
    b[:, 2, :] = 1
    return MundoVoxel(b)


# --- 3. caixas fazendo sombra --------------------------------------------------------------------------
def teste_sombras(m: Medidor, rapido):
    print("[sombras] quantidade de caixas que projetam sombra (sol)", flush=True)
    linhas = []
    for n in ([100, 1000, 4000] if rapido else [0, 100, 500, 1000, 2000, 4000, 8000]):
        m.limpar()
        mundo = mundo_plano(96)
        m.r.carregar_mundo(mundo)
        rng = np.random.default_rng(3)
        base = np.column_stack([rng.uniform(4, 92, n), np.full(n, 3.0), rng.uniform(4, 92, n)])
        tam = np.column_stack([rng.uniform(0.4, 1.2, n), rng.uniform(0.5, 3.0, n), rng.uniform(0.4, 1.2, n)])
        m.r.definir_objetos(base, tam)
        mn = base - tam * (0.5, 0, 0.5)
        m.r.caixas_sombra = np.concatenate([mn, mn + tam], axis=1).astype(np.float32)
        cam = m.cam
        cam.alvo = np.array([48.0, 3.0, 48.0])
        cam.distancia, cam.pitch, cam.yaw = 60.0, 50.0, 30.0
        lin = {"caixas": n}
        for modo in ("nenhuma", "zpass", "zfail"):
            m.r.modo_sombra = modo
            ms, p95, _ = m.medir(QUADROS // (3 if rapido else 1))
            st = m.r.stats
            lin[f"ms_{modo}"] = round(ms, 2)
            lin[f"fps_{modo}"] = round(1000 / ms, 1)
            if modo != "nenhuma":
                lin[f"tri_{modo}"] = st.triangulos_sombra
                lin[f"ms_cpu_{modo}"] = round(st.ms_sombra_cpu, 2)
        linhas.append(lin)
        print("  ", lin, flush=True)
    salvar_csv("3d_sombras.csv", linhas)
    plt = plt_()
    fig, ax = plt.subplots(figsize=(6, 3.4), dpi=150)
    x = [l["caixas"] for l in linhas]
    for modo, mk, nome in (("nenhuma", "o-", "sem sombra"), ("zpass", "s-", "z-pass (Heidmann)"),
                           ("zfail", "^-", "z-fail (Carmack)")):
        ax.plot(x, [l[f"ms_{modo}"] for l in linhas], mk, label=nome)
    linha_60fps(ax, x[-1])
    ax.set_xlabel("caixas projetando sombra")
    ax.set_ylabel("tempo por quadro (ms)")
    ax.set_title("Volumes de sombra com stencil (luz do sol)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(SAIDA / "3d_sombras.png")


# --- 4. lâmpadas com sombra ------------------------------------------------------------------------------
def teste_luzes(m: Medidor, rapido):
    print("[luzes] lâmpadas com sombra (noite) na ilha do demo", flush=True)
    linhas = []
    m.limpar()
    mundo, info = gerar_ilha(96, semente=6, ilhas=2)
    m.r.carregar_mundo(mundo)
    cam = m.cam
    cam.alvo = np.array([48.0, 14.0, 48.0])
    cam.distancia, cam.pitch, cam.yaw = 55.0, 55.0, 20.0
    rng = np.random.default_rng(4)
    livres = np.array(info["livres"], np.float32)
    for n in ([0, 4, 16] if rapido else [0, 1, 2, 4, 8, 16, 32]):
        pos = livres[rng.choice(len(livres), n, replace=False)] + (0, 2.5, 0) if n else []
        lin = {"luzes": n}
        for modo in ("nenhuma", "zpass", "zfail"):
            m.r.sol = None
            m.r.modo_sombra = modo
            m.r.luzes = [{"pos": tuple(p), "cor": (1, 0.8, 0.5), "raio": 10.0, "sombras": True} for p in pos]
            ms, _, _ = m.medir(QUADROS // (3 if rapido else 2))
            st = m.r.stats
            lin[f"ms_{modo}"] = round(ms, 2)
            if modo != "nenhuma":
                lin[f"tri_{modo}"] = st.triangulos_sombra
        linhas.append(lin)
        print("  ", lin, flush=True)
    salvar_csv("3d_luzes.csv", linhas)
    plt = plt_()
    fig, ax = plt.subplots(figsize=(6, 3.4), dpi=150)
    x = [l["luzes"] for l in linhas]
    for modo, mk, nome in (("nenhuma", "o-", "luzes sem sombra"), ("zpass", "s-", "z-pass"), ("zfail", "^-", "z-fail")):
        ax.plot(x, [l[f"ms_{modo}"] for l in linhas], mk, label=nome)
    linha_60fps(ax, x[-1])
    ax.set_xlabel("lâmpadas (raio 10 blocos)")
    ax.set_ylabel("tempo por quadro (ms)")
    ax.set_title("Custo por luz com volumes de sombra")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(SAIDA / "3d_luzes.png")


# --- 5. billboards ---------------------------------------------------------------------------------------
def teste_billboards(m: Medidor, rapido):
    print("[billboards] personagens em billboard", flush=True)
    linhas = []
    for n in ([100, 5000, 20000] if rapido else [100, 1000, 5000, 10000, 20000, 50000]):
        m.limpar()
        m.r.carregar_mundo(mundo_plano(96))
        rng = np.random.default_rng(5)
        pos = np.column_stack([rng.uniform(2, 94, n), np.full(n, 3.0), rng.uniform(2, 94, n)])
        tiles = rng.integers(0, 4, n) + 96
        c, l = tiles % 12, tiles // 12
        uv = np.column_stack([c / 12, 1 - (l + 1) / 11, (c + 1) / 12, 1 - l / 11])
        m.r.definir_billboards(pos, np.ones((n, 2)), uv)
        cam = m.cam
        cam.alvo = np.array([48.0, 3.0, 48.0])
        cam.distancia, cam.pitch, cam.yaw = 50.0, 40.0, 30.0
        lin = {"billboards": n}
        for sombra in (False, True):
            m.r.modo_sombra = "zfail" if sombra else "nenhuma"
            m.r.caixas_sombra_dinamicas = (np.concatenate([pos - (0.22, 0, 0.22), pos + (0.22, 0.8, 0.22)], 1)
                                           .astype(np.float32) if sombra else np.zeros((0, 6), np.float32))
            ms, _, _ = m.medir(QUADROS // (3 if rapido else 2), girar=2.0)
            lin["ms_com_sombra" if sombra else "ms_sem_sombra"] = round(ms, 2)
            lin["visiveis"] = m.r.stats.billboards_desenhados
        linhas.append(lin)
        print("  ", lin, flush=True)
    salvar_csv("3d_billboards.csv", linhas)
    plt = plt_()
    fig, ax = plt.subplots(figsize=(6, 3.4), dpi=150)
    x = [l["billboards"] for l in linhas]
    ax.plot(x, [l["ms_sem_sombra"] for l in linhas], "o-", label="billboards")
    ax.plot(x, [l["ms_com_sombra"] for l in linhas], "s-", label="billboards + sombra (caixa substituta)")
    linha_60fps(ax, x[-1])
    ax.set_xscale("log")
    ax.set_xlabel("personagens em billboard")
    ax.set_ylabel("tempo por quadro (ms)")
    ax.set_title("Billboards (refeitos na CPU a cada quadro)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(SAIDA / "3d_billboards.png")


# --- 6. distribuição do tempo de quadro no mapa do demo -------------------------------------------------------
def teste_tempo_quadro(m: Medidor, rapido):
    print("[tempo de quadro] mapa do demo, câmera dando a volta", flush=True)
    m.limpar()
    mundo, info = gerar_ilha(64, semente=4)
    m.r.carregar_mundo(mundo)
    cam = m.cam
    cam.alvo = np.array([32.0, 13.0, 32.0])
    cam.distancia, cam.pitch, cam.yaw = 18.0, 35.0, 0.0
    linhas, series = [], {}
    q = 120 if rapido else 360
    for nome, modo, cull in (("sem sombra", "nenhuma", True), ("z-pass", "zpass", True),
                             ("z-fail", "zfail", True), ("z-fail sem culling", "zfail", False)):
        m.r.modo_sombra, m.r.culling = modo, cull
        cam.yaw = 0.0
        ms, p95, tempos = m.medir(q, girar=360.0 / q)
        series[nome] = tempos
        linhas.append({"configuracao": nome, "ms_medio": round(ms, 2), "ms_p50": round(float(np.percentile(tempos, 50)), 2),
                       "ms_p95": round(p95, 2), "ms_p99": round(float(np.percentile(tempos, 99)), 2),
                       "fps_medio": round(1000 / ms, 1)})
        print("  ", linhas[-1], flush=True)
    salvar_csv("3d_tempo_quadro.csv", linhas)
    plt = plt_()
    fig, ax = plt.subplots(figsize=(6, 3.4), dpi=150)
    for nome, t in series.items():
        ax.plot(np.linspace(0, 360, len(t)), t, lw=1, label=nome)
    linha_60fps(ax, 360)
    ax.set_xlabel("ângulo da câmera (graus)")
    ax.set_ylabel("tempo do quadro (ms)")
    ax.set_title("Mapa do demo com a câmera dando uma volta")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(SAIDA / "3d_tempo_quadro.png")


def main():
    global QUADROS
    ap = argparse.ArgumentParser()
    ap.add_argument("--parte", action="append",
                    choices=["aabb", "culling", "sombras", "luzes", "billboards", "tempo"])
    ap.add_argument("--rapido", action="store_true")
    a = ap.parse_args()
    partes = a.parte or ["aabb", "culling", "sombras", "luzes", "billboards", "tempo"]
    if a.rapido:
        QUADROS = 45
    SAIDA.mkdir(exist_ok=True)
    if "aabb" in partes:
        teste_aabb(a.rapido)
    resto = [p for p in partes if p != "aabb"]
    if resto:
        m = Medidor()
        (SAIDA / "3d_ambiente.txt").write_text(
            f"GPU: {m.j.info_gl}\nOpenGL: {GL.glGetString(GL.GL_VERSION).decode()}\n"
            f"stencil: {m.j.bits_stencil} bits\nCPU: {platform.processor()}\nPython: {platform.python_version()}\n"
            f"NumPy: {np.__version__}\nSO: {platform.platform()}\nJanela: {W}x{H}, sem vsync\n", encoding="utf-8")
        for p, f in (("culling", teste_culling), ("sombras", teste_sombras), ("luzes", teste_luzes),
                     ("billboards", teste_billboards), ("tempo", teste_tempo_quadro)):
            if p in resto:
                f(m, a.rapido)
        m.j.encerrar()
    print("ok")


if __name__ == "__main__":
    main()
