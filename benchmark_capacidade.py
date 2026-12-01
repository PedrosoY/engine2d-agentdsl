"""Quantos sprites cabem na tela: tempo por quadro com N GameObjects (SpriteRenderer), metade se mexendo,
com algumas texturas diferentes — o caso típico de um jogo (inimigos, tiros, partículas).

    python benchmark_capacidade.py                 → tabela no terminal + resultados/capacidade.csv
    python benchmark_capacidade.py --perfil 5000   → onde o tempo vai (cProfile), com 5000 sprites
    python benchmark_capacidade.py --particulas    → só partículas (EmissorParticulas), até 100 mil
"""
import csv
import math
import random
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))

from OpenGL import GL  # noqa: E402

from engine2d import Cena, Componente, EmissorParticulas, Motor, SpriteRenderer  # noqa: E402

IMAGENS = ["assets/estrela.png", "assets/bola.png", "assets/caixa.png", "assets/moeda.png" if (RAIZ / "assets/moeda.png").exists()
           else "assets/anel.png"]


class Vagar(Componente):
    """Anda em círculo (para metade dos objetos se mexer a cada quadro)."""
    def iniciar(self):
        self.t = random.uniform(0, 6.28)
        self.cx, self.cy = self.transform.x, self.transform.y

    def atualizar(self, dt):
        self.t += dt
        self.transform.x = self.cx + math.cos(self.t) * 30
        self.transform.y = self.cy + math.sin(self.t) * 30
        self.transform.rotacao += 90 * dt


def montar(m, n):
    random.seed(3)
    cena = Cena()
    m.carregar_cena(cena)
    for i in range(n):
        comps = [SpriteRenderer(imagem=IMAGENS[i % len(IMAGENS)], ordem=i % 3)]
        if i % 2 == 0:
            comps.append(Vagar())
        cena.criar("s", random.uniform(0, 1280), random.uniform(0, 720), componentes=comps)
    return cena


def medir(n, quadros=90):
    m = Motor(1280, 720, visivel=False, editor=False, vsync=False, pasta_assets=RAIZ)
    montar(m, n)
    for _ in range(10):
        m.passo(1 / 60)
    GL.glFinish()
    t = time.perf_counter()
    for _ in range(quadros):
        m.passo(1 / 60)
    GL.glFinish()
    ms = (time.perf_counter() - t) / quadros * 1000
    tempos = dict(m.tempos)
    st = m.renderizador.stats
    m.encerrar()
    return ms, tempos, st.chamadas_desenho


def medir_particulas(n, quadros=90):
    """10 emissores soltando partículas sem parar até somarem ``n`` vivas."""
    m = Motor(1280, 720, visivel=False, editor=False, vsync=False, pasta_assets=RAIZ)
    cena = Cena()
    m.carregar_cena(cena)
    for i in range(10):
        cena.criar("fogo", 120 + i * 115, 360, componentes=[EmissorParticulas(
            imagem=IMAGENS[i % len(IMAGENS)], taxa=n / 10 / 1.5 * 1.3, vida=1.5, vida_variacao=0.2,
            max_particulas=n // 10, velocidade=150, gravidade=60, tamanho_inicial=0.6, tamanho_final=0.1)])
    for _ in range(150):                 # enche até o limite (2,5 s de jogo)
        m.passo(1 / 60)
    GL.glFinish()
    t = time.perf_counter()
    for _ in range(quadros):
        m.passo(1 / 60)
    GL.glFinish()
    ms = (time.perf_counter() - t) / quadros * 1000
    vivas = sum(go.obter(EmissorParticulas).quantidade for go in cena.objetos)
    tempos, dc = dict(m.tempos), m.renderizador.stats.chamadas_desenho
    m.encerrar()
    return ms, vivas, tempos, dc


def perfil(n):
    import cProfile
    import pstats
    m = Motor(1280, 720, visivel=False, editor=False, vsync=False, pasta_assets=RAIZ)
    montar(m, n)
    for _ in range(10):
        m.passo(1 / 60)
    pr = cProfile.Profile()
    pr.enable()
    for _ in range(60):
        m.passo(1 / 60)
    GL.glFinish()
    pr.disable()
    pstats.Stats(pr).sort_stats("tottime").print_stats(18)
    m.encerrar()


def main():
    if "--perfil" in sys.argv:
        perfil(int(sys.argv[sys.argv.index("--perfil") + 1]))
        return
    sufixo = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ""
    if "--particulas" in sys.argv:
        linhas = []
        for n in (1000, 10000, 50000, 100000):
            ms, vivas, t, dc = medir_particulas(n)
            linhas.append({"particulas": vivas, "ms_quadro": round(ms, 2), "fps": round(1000 / ms, 1),
                           "ms_atualizar": round(t["atualizar"], 2), "ms_render": round(t["render"], 2),
                           "draw_calls": dc})
            print(linhas[-1], flush=True)
        with open(RAIZ / "resultados" / f"capacidade_particulas{sufixo}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(linhas[0]))
            w.writeheader()
            w.writerows(linhas)
        return
    linhas = []
    for n in (1000, 2000, 5000, 10000, 20000):
        ms, t, dc = medir(n)
        linhas.append({"sprites": n, "ms_quadro": round(ms, 2), "fps": round(1000 / ms, 1),
                       "ms_atualizar": round(t["atualizar"], 2), "ms_ui": round(t["ui"], 2),
                       "ms_render": round(t["render"], 2), "draw_calls": dc})
        print(linhas[-1], flush=True)
    with open(RAIZ / "resultados" / f"capacidade{sufixo}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]))
        w.writeheader()
        w.writerows(linhas)


if __name__ == "__main__":
    main()
