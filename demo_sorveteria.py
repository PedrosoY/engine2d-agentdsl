"""Demonstração: a Fábrica de Sorvete jogando SOZINHA, da fase 1 até a franquia, mostrando a AgentDSL.

O demo faz o que um jogador faria em cada fase: lê a lição, digita o programa em cada janela de código,
aperta Executar e espera os robôs cumprirem o objetivo. Os programas são as soluções das fases
(Assets/Scripts/Fases.py), e tudo o que acontece na fábrica vem deles: nada é simulado por fora.

Roda numa cópia temporária do projeto (o seu progresso salvo não é mexido).

    python demo_sorveteria.py                   numa janela
    python demo_sorveteria.py --tela-cheia
    python demo_sorveteria.py --velocidade 4    já começa em 4x
    python demo_sorveteria.py --fase 6          começa na fase 6

Teclas durante o demo:
    Espaço        pausa / continua
    + / -         mais rápido / mais devagar  (1/4x, 1/2x, 1x, 2x, 4x, 8x, 16x)
    1 ... 6       1x, 2x, 4x, 8x, 16x, 1/2x
    N             pula a espera atual (leitura da lição, tela de vitória)
    Esc           sai
"""
from __future__ import annotations

import argparse
import math
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

VELOCIDADES = [0.25, 0.5, 1.0, 2.0, 4.0, 8.0, 16.0]
ATALHOS = {"1": 1.0, "2": 2.0, "3": 4.0, "4": 8.0, "5": 16.0, "6": 0.5}
PASSO_MAX = 4.0          # acima disso, vários passos do jogo por quadro (o jogo não pula etapas)
LETRAS_POR_SEGUNDO = 70

# o que cada programa mostra da linguagem (aparece no painel do demo)
DICAS = [
    "Um objetivo e uma sequência de comandos: perguntar, pegar, pôr o sorvete e entregar.",
    "!produzir no fim do plano faz o robô repetir o objetivo para sempre.",
    "A casquinha quebrou? -!montar trata a falha e o robô continua de onde parou (entregar).",
    "pedido_sabor(S): a variável S recebe o sabor que o cliente pediu.",
    "Vários planos para !caldar: o primeiro que serve é usado (nada = sem calda).",
    "feitos(N) é memória: a cada 3 sorvetes o robô limpa a máquina antes de entupir.",
    "Mentes separadas: contar(todos, anotado(N)) evita perguntar duas vezes ao mesmo cliente.",
    "contar(robo2, fazer(N, K, T)) põe a crença na mente do robo2, que reage com +fazer (painel Mentes).",
    "enquanto esperando(N): se o cliente vai embora, o robô percebe, desiste e larga o sorvete.",
    "O cliente mudou de ideia: o atendente desmente e conta de novo; o sorveteiro desiste do pedido velho.",
    "A regra disponivel(R) :- ... deduz quem está livre; o sorveteiro desmente ocupado(Eu) ao terminar.",
    "O gerente compra robôs; o novato consulta os colegas: consultar(todos, anotado(_N)).",
    "Quatro robôs, tudo junto: regras, fonte, desistir, enquanto e recados entre atendentes e sorveteiros.",
]


class Piloto:
    """Joga as fases em ordem, como um jogador digitando as soluções. É um gerador: cada ``next``
    avança um pouquinho, e o tempo dele é o tempo de jogo (a velocidade do demo vale para tudo)."""

    def __init__(self, motor, cena, vel, primeira=0):
        self.motor, self.cena, self.vel = motor, cena, vel
        self.t = 0.0
        self.dt = 0.0
        self.pular = False
        self.titulo, self.texto = "Fábrica de Sorvete", "o jogo vai se jogar sozinho"
        self.fase_atual = primeira
        self.acabou = False
        self._rot = self._roteiro(primeira)

    @property
    def ui(self):
        return self.cena.servicos["interface"]

    @property
    def loja(self):
        return self.cena.servicos["loja"]

    def legenda(self, titulo, texto=""):
        self.titulo, self.texto = titulo, texto
        print(f"[{self.t / 60:5.1f} min] {titulo}" + (f" | {texto}" if texto else ""), flush=True)

    def avancar(self, dt):
        self.dt = dt
        self.t += dt
        if not self.acabou:
            try:
                next(self._rot)
            except StopIteration:
                self.acabou = True

    def esperar(self, seg):
        fim = self.t + seg
        self.pular = False
        while self.t < fim and not self.pular:
            yield
        self.pular = False

    def digitar(self, alvo, texto):
        ui = self.ui
        ui.aba = alvo
        ed = ui.editores[alvo]
        ed.marcas = {}
        k = 0.0
        while k < len(texto):
            k = min(len(texto), k + LETRAS_POR_SEGUNDO * self.dt)
            ed.definir_texto(texto[:int(k)])
            ed.lin = len(ed.linhas) - 1
            ed.col = len(ed.linhas[-1])
            ed.focado = True
            yield
        ed.focado = False

    def mostrar_mentes(self, ligar):
        """Nas fases em que os robôs conversam, abre o painel Mentes (F2) acima da faixa do demo."""
        painel = self.motor.paineis.get("f2")
        if painel is not None:
            painel.area = (8, 54, 400, 594)
            painel.visivel = ligar

    def _roteiro(self, primeira):
        from Fases import FASES, nome_janela
        ui, loja = self.ui, self.loja
        self.legenda("Fábrica de Sorvete", f"{len(FASES)} fases, cada uma ensina uma parte da AgentDSL")
        yield from self.esperar(3)
        for i in range(primeira, len(FASES)):
            f = FASES[i]
            self.fase_atual = i
            ui.abrir_fase(i)
            self.legenda(f"Fase {i + 1}: {f['titulo']}", "lendo a lição...")
            yield from self.esperar(4)
            for tentativa in range(2):
                for alvo, codigo in f["solucao"].items():
                    self.legenda(f"Fase {i + 1}: {f['titulo']}", f"escrevendo na janela \"{nome_janela(alvo)}\"")
                    yield from self.digitar(alvo, codigo)
                self.legenda(f"Fase {i + 1}: {f['titulo']}", DICAS[i])
                yield from self.esperar(1)
                if not ui.executar():
                    self.legenda("O programa tem erro", str(ui.erros))
                    return
                self.mostrar_mentes(any(p in c for c in f["solucao"].values()
                                        for p in ("contar(", "pedir(", "consultar(", "desmentir(")))
                while loja.estado == "jogando":
                    yield
                if loja.estado == "vitoria":
                    break
                self.legenda("O tempo acabou", "tentando de novo")
                yield from self.esperar(2)
                ui.abrir_fase(i)
            t = int(loja.tempo)
            self.legenda(f"Fase {i + 1} concluída", f"{loja.estrelas} estrela(s) em {t // 60}:{t % 60:02d}"
                         f" · {loja.vendas} vendas · {loja.falhas} falhas tratadas pelos robôs")
            yield from self.esperar(4 if i < len(FASES) - 1 else 6)
        self.legenda("Fim da demonstração", "a franquia abriu: a fábrica inteira foi programada com a AgentDSL")
        while True:
            yield


def criar_painel(piloto):
    import pygame
    from engine2d import Componente

    class PainelDemo(Componente):
        """Faixa do demo, embaixo da fábrica: o que está acontecendo, a velocidade e os controles."""

        def desenhar_ui(self, ui):
            ui.depois(self._desenhar)

        def _desenhar(self, ui):
            m = self.motor
            iface = self.cena.servicos.get("interface")
            medidas = sys.modules.get(type(iface).__module__) if iface is not None else None
            mundo_w = getattr(medidas, "MUNDO_W", 770)
            if iface is not None:
                iface.reserva_baixo = 70          # o painel Mentes termina acima desta faixa
            r = pygame.Rect(8, ui.altura - 64, max(420, mundo_w - 16), 58)
            ui.retangulo(r, (14, 16, 24, 235), borda=(250, 200, 80), raio=8)
            estado = "PAUSADO" if m.pausado else f"DEMO {piloto.vel:g}x"
            cor = (255, 120, 110) if m.pausado else (250, 205, 80)
            ui.retangulo((r.x + 8, r.y + 8, 104, 20), (60, 40, 30) if m.pausado else (50, 44, 24), raio=5)
            ui.texto(r.x + 60, r.y + 18, estado, 12, ancora="center", negrito=True, cor=cor, sombra=False)
            ui.texto(r.x + 122, r.y + 18, piloto.titulo, 15, ancora="midleft", negrito=True, sombra=False)
            ui.texto(r.x + 10, r.y + 41, piloto.texto[:max(30, (r.w - 330) // 7)], 13, ancora="midleft", cor=(225, 228, 238),
                     sombra=False)
            n = len(DICAS)
            for k in range(n):
                feito = k < piloto.fase_atual or (k == piloto.fase_atual and piloto.loja.estado == "vitoria")
                atual = k == piloto.fase_atual
                cx = r.right - 14 - (n - 1 - k) * 15
                ui.circulo((cx, r.y + 17), 5, (120, 220, 130) if feito else ((250, 205, 80) if atual else (70, 74, 90)))
            ui.texto(r.right - 10, r.y + 41, "Espaço pausa · + / - velocidade · N pula · Esc sai", 11,
                     ancora="midright", cor=(140, 146, 165), sombra=False)
            if m.pausado:
                a = int(140 + 100 * math.sin(time.perf_counter() * 4))
                ui.texto(mundo_w // 2, ui.altura // 2, "PAUSADO", 40, ancora="center", negrito=True, cor=(255, 255, a))

    return PainelDemo()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tela-cheia", action="store_true")
    ap.add_argument("--velocidade", type=float, default=1.0)
    ap.add_argument("--fase", type=int, default=1, help="fase inicial (1 a 12)")
    ap.add_argument("--teste", action="store_true", help="sem janela e no máximo da velocidade (confere o fim)")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    if args.teste:
        os.environ["ENGINE2D_OCULTO"] = "1"
    import pygame
    import agentdsl.componente  # noqa: F401  (registra os componentes da DSL)
    from engine2d import Cena, Motor
    from engine2d.projeto import Projeto

    tmp = Path(tempfile.mkdtemp(prefix="demo_sorveteria_")) / "ProjetoSorveteria"
    shutil.copytree(RAIZ / "ProjetoSorveteria", tmp,
                    ignore=shutil.ignore_patterns("Saves", "Library", "__pycache__", "erros.log"))
    proj = Projeto(tmp)
    os.chdir(tmp)
    proj.carregar_scripts()
    if proj.erros_scripts:
        print("ERRO nos scripts:", proj.erros_scripts)
        return 1
    largura, altura = proj.largura, proj.altura
    if args.tela_cheia and not args.teste:     # tela cheia no tamanho real do monitor
        pygame.init()
        info = pygame.display.Info()
        largura, altura = info.current_w, info.current_h
    # por padrão a janela abre maximizada (do tamanho da área livre da tela) e a interface se ajusta
    motor = Motor(largura, altura, "Fábrica de Sorvete — demonstração", pasta_assets=tmp, editor=False,
                  visivel=not args.teste, vsync=not args.teste, tela_cheia=args.tela_cheia and not args.teste,
                  maximizada=not args.tela_cheia and not args.teste)
    motor.configurar_projeto(proj.configuracoes())
    motor.sair_com_esc = False
    cena = Cena("Loja")
    cena.carregar(proj.cena_inicial)
    motor.carregar_cena(cena)
    motor.passo(1 / 60)
    vel = 16.0 if args.teste else min(VELOCIDADES, key=lambda v: abs(v - args.velocidade))
    piloto = Piloto(motor, cena, vel, primeira=max(0, min(len(DICAS) - 1, args.fase - 1)))
    cena.criar("Demo", componentes=[criar_painel(piloto)])
    aplicada = None
    motor.rodando = True
    anterior = time.perf_counter()
    try:
        while motor.rodando:
            agora = time.perf_counter()
            dt = 1 / 60 if args.teste else min(agora - anterior, 0.05)
            anterior = agora
            motor.entrada.novo_quadro()
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    motor.rodando = False
                    continue
                if motor.tratar_evento_janela(ev):
                    continue
                if ev.type == pygame.KEYDOWN:
                    nome = pygame.key.name(ev.key)
                    if nome == "escape":
                        motor.rodando = False
                        continue
                    if nome == "space":
                        motor.pausado = not motor.pausado
                        continue
                    if nome in ("+", "=", "[+]", "keypad +", "up"):
                        piloto.vel = VELOCIDADES[min(len(VELOCIDADES) - 1, VELOCIDADES.index(piloto.vel) + 1)]
                        continue
                    if nome in ("-", "[-]", "keypad -", "down"):
                        piloto.vel = VELOCIDADES[max(0, VELOCIDADES.index(piloto.vel) - 1)]
                        continue
                    if nome in ATALHOS:
                        piloto.vel = ATALHOS[nome]
                        continue
                    if nome == "n":
                        piloto.pular = True
                        continue
                motor.entrada.processar(ev)
            # os botões x1/x2/x4 do próprio jogo também valem
            if aplicada is not None and motor.escala_tempo != aplicada and motor.escala_tempo in VELOCIDADES:
                piloto.vel = motor.escala_tempo
            n = max(1, math.ceil(piloto.vel / PASSO_MAX))
            escala = piloto.vel / n
            for i in range(n):
                if i:
                    motor.entrada.novo_quadro()
                motor.escala_tempo = aplicada = escala
                motor.passo(dt)
                motor.quadro += 1
                if not motor.pausado:
                    piloto.avancar(dt * escala)
            if args.teste and (piloto.acabou or piloto.titulo == "Fim da demonstração"):
                break
            if args.teste and piloto.t > 60 * 60:
                print("Teste passou de 60 min de jogo; parando")
                break
    finally:
        loja = cena.servicos.get("loja")
        if loja is not None:
            print(f"Fim do demo: fase {loja.i + 1} estado={loja.estado} zerou={loja.progresso.get('zerou', False)} "
                  f"tempo de jogo={piloto.t / 60:.1f} min")
        motor.encerrar()
        proj.descarregar()
        os.chdir(RAIZ)
        shutil.rmtree(tmp.parent, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
