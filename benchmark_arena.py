"""Quantos inimigos a Arena aguenta: carrega o ProjetoArena, invoca N inimigos (cada um com agente
da DSL, física e componentes) em volta do jogador e mede o tempo por quadro.

    python benchmark_arena.py                 → tabela (e resultados/arena.csv)
    python benchmark_arena.py --perfil 800    → onde o tempo vai com 800 inimigos
"""
import csv
import os
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("ENGINE2D_OCULTO", "1")


def preparar(n, modelos=("zumbi", "morcego", "goblin", "rato", "fantasma", "morcego")):
    import agentdsl.componente  # noqa: F401
    from engine2d import Cena, Motor
    from engine2d.projeto import Projeto
    proj = Projeto(str(RAIZ / "ProjetoArena"))
    os.chdir(proj.raiz)
    proj.carregar_scripts()
    m = Motor(proj.largura, proj.altura, proj.nome, pasta_assets=proj.raiz, editor=False, visivel=False, vsync=False)
    m.configurar_projeto(proj.configuracoes())
    cena = Cena("Principal")
    cena.carregar(proj.cena_inicial)
    m.carregar_cena(cena)
    m.passo(1 / 60)
    g = cena.servicos["gerente"]
    g.jogador.vida = g.jogador.vida_max = 1e9          # o jogador não morre no teste
    g.subir_nivel = lambda: None                       # nem abre a tela de melhoria
    srv = cena.servicos["agentes"]
    srv.pode_invocar = lambda modelo: True
    for i in range(n):
        srv.invocar(modelos[i % len(modelos)], 1)
    for _ in range(20):
        m.passo(1 / 60)
    return m, cena, proj


def medir(n, quadros=60):
    m, cena, proj = preparar(n)
    t = time.perf_counter()
    for _ in range(quadros):
        m.passo(1 / 60)
    ms = (time.perf_counter() - t) / quadros * 1000
    vivos = len(cena.com_tag("inimigo"))
    tempos = dict(m.tempos)
    m.encerrar()
    proj.descarregar()
    os.chdir(RAIZ)
    return ms, vivos, tempos


def main():
    if "--perfil" in sys.argv:
        import cProfile
        import pstats
        m, cena, proj = preparar(int(sys.argv[sys.argv.index("--perfil") + 1]))
        pr = cProfile.Profile()
        pr.enable()
        for _ in range(40):
            m.passo(1 / 60)
        pr.disable()
        pstats.Stats(pr).sort_stats("tottime").print_stats(22)
        m.encerrar()
        return
    sufixo = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else ""
    linhas = []
    for n in (100, 250, 500, 700, 1000):
        ms, vivos, t = medir(n)
        linhas.append({"inimigos": vivos, "ms_quadro": round(ms, 2), "fps": round(1000 / ms, 1),
                       "ms_atualizar": round(t["atualizar"], 2), "ms_render": round(t["render"], 2)})
        print(linhas[-1], flush=True)
    with open(RAIZ / "resultados" / f"arena{sufixo}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]))
        w.writeheader()
        w.writerows(linhas)


if __name__ == "__main__":
    main()
