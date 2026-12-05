"""Interface do jogo: barra do alto, lição da fase, janelas de código (abas), saída, mapa de fases e telas
de vitória. A fábrica fica à esquerda (mundo da engine); o painel de programação, à direita."""
import math

import pygame

from engine2d import Componente
from engine2d.projeto import ACOES_DSL, PERCEPCOES_DSL
from Cardapio import BANCADAS, CALDAS, COBERTURAS, LEGENDAS, ROBOS, SABORES
from EditorCodigo import EditorCodigo
from Fases import FASES, nome_janela, texto_objetivo

W, H = 1280, 720
TOPO = 48
PX, PW = 778, 494                    # painel da direita
MUNDO_W = 770
COR = {"fundo": (24, 26, 34), "painel": (32, 35, 46), "borda": (62, 68, 88), "texto": (226, 228, 236),
       "fraco": (150, 156, 175), "verde": (80, 190, 110), "vermelho": (200, 80, 80), "amarelo": (250, 210, 90),
       "azul": (110, 170, 250), "barra": (18, 20, 28)}
COR_LOG = {"erro": (255, 120, 110), "falha": (250, 190, 100), "venda": (140, 230, 150), "print": (150, 200, 255),
           "mensagem": (215, 170, 255),
           "info": (200, 205, 220)}
PALAVRAS = ("nao", "verdadeiro", "nada", "robo", "todos")
COMUNICACAO = (("contar(", "contar", "põe uma crença na cabeça de outro robô: contar(robo2, pronto)"),
               ("pedir(", "pedir", "dá um objetivo a outro robô: pedir(robo2, limpar_maquina)"),
               ("desmentir(", "desmentir", "tira uma crença de outro robô: desmentir(robo2, pronto)"))


def quebrar(fonte, texto, largura):
    linhas = []
    for par in texto.split("\n"):
        atual = ""
        for palavra in par.split(" "):
            teste = (atual + " " + palavra).strip()
            if fonte.size(teste)[0] <= largura or not atual:
                atual = teste
            else:
                linhas.append(atual)
                atual = palavra
        linhas.append(atual)
    return linhas


def botao(ui, ent, rect, rotulo, cor=(58, 64, 84), cor_texto=COR["texto"], tamanho=14, ativo=True, livre=True):
    r = pygame.Rect(rect)
    ui.bloquear(r)
    sobre = livre and ativo and r.collidepoint(ent.mouse_tela)
    c = tuple(min(255, v + 22) for v in cor) if sobre else cor
    if not ativo:
        c = (48, 50, 60)
    ui.retangulo(r, c, borda=COR["borda"], raio=6)
    ui.texto(r.centerx, r.centery, rotulo, tamanho, ancora="center", negrito=True,
             cor=cor_texto if ativo else (120, 120, 130), sombra=False)
    if sobre and ent.clicou(1):
        ent.consumir_clique()
        return True
    return False


def estrela(ui, cx, cy, r, cheia):
    pts = []
    for k in range(10):
        ang = -math.pi / 2 + k * math.pi / 5
        rr = r if k % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    pygame.draw.polygon(ui.surface, (250, 205, 70) if cheia else (70, 72, 86), pts)
    pygame.draw.polygon(ui.surface, (40, 30, 20), pts, 1)


class Interface(Componente):
    def iniciar(self):
        self.cena.servicos["interface"] = self
        self.loja = self.cena.servicos["loja"]
        self.tela = "inicio"           # inicio | jogo
        self.mapa = False              # mapa de fases aberto por cima do jogo
        self.licao_aberta = True
        self.editores = {}
        self.abas = []
        self.aba = None
        self.erros = {}
        self.status = ("", COR["fraco"])
        self.t = 0.0

    # --- ações (também usadas pelo modo demonstração) ------------------------------------------------
    def abrir_fase(self, i):
        self.loja.carregar_fase(i)
        f = self.loja.fase
        salvos = self.loja.codigos_salvos(self.loja.i)
        self.abas = list(f["solucao"])
        self.editores = {}
        for alvo in self.abas:
            ed = EditorCodigo(salvos.get(alvo, f["inicial"].get(alvo, "")))
            ed.fonte_sugestoes = self._sugestoes
            self.editores[alvo] = ed
        self.aba = self.abas[0]
        self.erros = {a: [] for a in self.abas}
        self.status = ("Escreva o programa e aperte Executar (Ctrl+Enter).", COR["fraco"])
        self.tela, self.mapa = "jogo", False
        self.licao_aberta = True
        self.motor.escala_tempo = 1.0

    def executar(self):
        textos = {alvo: ed.texto for alvo, ed in self.editores.items()}
        ok, diags = self.loja.aplicar_programa(textos)
        self.erros = {a: [d for d in diags.get(a, []) if d[2] == "erro"] for a in self.abas}
        for alvo, ed in self.editores.items():
            ed.marcas = {lin - 1: grav for lin, _, grav in diags.get(alvo, [])}
            if ok:
                ed.destaques = {k: 1.0 for k in range(len(ed.linhas))}
        if ok:
            avisos = sum(len(v) for v in diags.values())
            self.status = ("Rodando!" + (f"  ({avisos} aviso(s): veja as linhas amarelas)" if avisos else ""),
                           COR["verde"])
        else:
            primeira = next(a for a in self.abas if self.erros[a])
            self.aba = primeira
            self.status = ("O programa tem erro: corrija a linha marcada.", COR["vermelho"])
        return ok

    def parar(self):
        self.loja.parar()
        self.status = ("Parado. Aperte Executar para começar de novo.", COR["fraco"])

    def mostrar_solucao(self):
        for alvo, ed in self.editores.items():
            ed.definir_texto(self.loja.fase["solucao"][alvo])
            ed.marcas = {}
        self.status = ("Esta é a solução. Aperte Executar para ver funcionando.", COR["amarelo"])

    def proxima_fase(self):
        self.abrir_fase(min(self.loja.i + 1, len(FASES) - 1))

    def _sugestoes(self, prefixo, editor):
        voc = list(COMUNICACAO)
        for nome, (assin, _) in sorted(ACOES_DSL.items()):
            tem_args = bool(assin.tipos)
            voc.append((nome + ("(" if tem_args else ""), nome, assin.descricao))
        for (nome, ar) in sorted(PERCEPCOES_DSL):
            voc.append((nome + ("(" if ar else ""), nome, "percepção"))
        for nome in SABORES + CALDAS + COBERTURAS + BANCADAS + ROBOS + list(PALAVRAS):
            voc.append((nome, nome, ""))
        comeca = [v for v in voc if v[1].startswith(prefixo)]
        vistos, saida = set(), []
        for v in comeca:
            if v[0] not in vistos:
                vistos.add(v[0])
                saida.append(v)
        return saida

    # --- quadro ----------------------------------------------------------------------------------------
    def atualizar(self, dt):
        self.t += dt

    def desenhar_ui(self, ui):
        ui.depois(self._desenhar)      # por cima de tudo (nomes dos robôs, balões...)

    def _desenhar(self, ui):
        ent = self.motor.entrada
        if self.tela == "inicio":
            self._tela_fases(ui, ent, inicial=True)
            return
        modal = self.mapa or self.loja.estado in ("vitoria", "esgotado")
        self._teclas(ent, modal)
        self._barra_topo(ui, ent, not modal)
        self._painel(ui, ent, not modal)
        self._mundo(ui)
        if self.loja.estado == "vitoria" and not self.mapa:
            self._vitoria(ui, ent)
        elif self.loja.estado == "esgotado" and not self.mapa:
            self._esgotado(ui, ent)
        if self.mapa:
            self._tela_fases(ui, ent, inicial=False)

    def _teclas(self, ent, modal):
        ed = self.editores.get(self.aba)
        if ent.tecla_baixou("escape"):
            if ed is not None and ed.focado:
                ed.focado = False
            else:
                self.mapa = not self.mapa
            return
        if modal:
            return
        ctrl = ent.tecla("left ctrl") or ent.tecla("right ctrl")
        if ed is not None and ed.focado:
            if ed.teclado(ent) == "compilar":
                self.executar()
        elif ctrl and ent.tecla_baixou("return"):
            self.executar()
        if ent.clicou(1) and ent.mouse_tela[0] < MUNDO_W and ent.mouse_tela[1] > TOPO and ed is not None:
            ed.focado = False

    def _barra_topo(self, ui, ent, livre):
        loja, f = self.loja, self.loja.fase
        ui.retangulo((0, 0, W, TOPO), COR["barra"], raio=0, bloquear=True)
        ui.texto(14, 15, f"FASE {loja.i + 1}", 12, cor=COR["amarelo"], negrito=True, sombra=False)
        ui.texto(14, 31, f["titulo"], 16, ancora="midleft", negrito=True, sombra=False)
        txt, fr = loja.resumo_objetivo()
        ui.texto(250, 9, "Objetivo: " + texto_objetivo(f), 12, cor=COR["fraco"], sombra=False)
        ui.barra((250, 25, 270, 16), fr, cor=COR["verde"], texto=txt, tamanho=12)
        lim = f["objetivo"].get("tempo")
        t = int(loja.tempo)
        relogio = f"{t // 60}:{t % 60:02d}" + (f" / {lim // 60}:{lim % 60:02d}" if lim else "")
        cor_rel = COR["vermelho"] if lim and lim - loja.tempo < 20 else COR["texto"]
        ui.texto(540, 9, "tempo", 11, cor=COR["fraco"], sombra=False)
        ui.texto(540, 24, relogio, 17, cor=cor_rel, negrito=True, sombra=False)
        ui.texto(650, 9, "caixa", 11, cor=COR["fraco"], sombra=False)
        ui.texto(650, 24, f"${loja.dinheiro}", 17, cor=COR["amarelo"], negrito=True, sombra=False)
        x = PX
        ui.texto(x, 24, "velocidade", 11, ancora="midleft", cor=COR["fraco"], sombra=False)
        x += 66
        for v in (1, 2, 4):
            sel = abs(self.motor.escala_tempo - v) < 0.01
            if botao(ui, ent, (x, 11, 38, 26), f"x{v}", cor=(70, 120, 85) if sel else (52, 56, 72), livre=livre):
                self.motor.escala_tempo = float(v)
            x += 42
        painel = self.motor.paineis.get("f2")
        if painel is not None:
            if painel.area is None:
                painel.area = (8, TOPO + 8, 400, H - TOPO - 16)
            painel.legendas = LEGENDAS
            cor = (96, 70, 130) if painel.visivel else (52, 56, 72)
            if botao(ui, ent, (976, 11, 82, 26), "Mentes F2", cor=cor, tamanho=13, livre=livre):
                painel.visivel = not painel.visivel
        if botao(ui, ent, (W - 216, 11, 96, 26), "Recomeçar", livre=livre):
            self.abrir_fase(loja.i)
        if botao(ui, ent, (W - 116, 11, 104, 26), "Fases (Esc)", livre=livre):
            self.mapa = True

    def _painel(self, ui, ent, livre):
        f = self.loja.fase
        ui.retangulo((MUNDO_W, TOPO, W - MUNDO_W, H - TOPO), COR["fundo"], raio=0, bloquear=True)
        y = TOPO + 8
        # lição
        fonte = ui.fonte(13)
        if self.licao_aberta:
            linhas = quebrar(fonte, f["licao"], PW - 24)
            novidades = quebrar(ui.fonte(12, True), "Novo: " + f["comandos"], PW - 24) if f["comandos"] else []
            h = 34 + 17 * len(linhas) + 16 * len(novidades) + 8
        else:
            linhas, novidades, h = [], [], 32
        ui.retangulo((PX, y, PW, h), COR["painel"], borda=COR["borda"], raio=8)
        ui.texto(PX + 12, y + 16, "LIÇÃO", 12, ancora="midleft", cor=COR["azul"], negrito=True, sombra=False)
        ui.texto(PX + 60, y + 16, f["titulo"], 14, ancora="midleft", negrito=True, sombra=False)
        if botao(ui, ent, (PX + PW - 34, y + 5, 26, 22), "–" if self.licao_aberta else "+", livre=livre):
            self.licao_aberta = not self.licao_aberta
        yy = y + 32
        for ln in linhas:
            ui.texto(PX + 12, yy, ln, 13, cor=COR["texto"], sombra=False)
            yy += 17
        for ln in novidades:
            ui.texto(PX + 12, yy + 2, ln, 12, cor=COR["amarelo"], negrito=True, sombra=False)
            yy += 16
        y += h + 8
        # abas e botões
        x = PX
        for alvo in self.abas:
            rot = nome_janela(alvo) + (" (!)" if self.erros.get(alvo) else "")
            w = ui.fonte(13, True).size(rot)[0] + 22
            sel = alvo == self.aba
            cor = (60, 72, 104) if sel else (40, 44, 58)
            if botao(ui, ent, (x, y, w, 26), rot, cor=cor, tamanho=13, livre=livre):
                self.aba = alvo
            x += w + 4
        bx = PX + PW
        bx -= 84
        if botao(ui, ent, (bx, y, 84, 26), "Solução", cor=(70, 64, 46), tamanho=13, livre=livre):
            self.mostrar_solucao()
        bx -= 64
        if botao(ui, ent, (bx, y, 60, 26), "■ Parar", cor=(110, 50, 55), tamanho=13, livre=livre):
            self.parar()
        bx -= 94
        if botao(ui, ent, (bx, y, 90, 26), "Executar", cor=(44, 112, 64), tamanho=13, livre=livre):
            self.executar()
        y += 32
        # editor
        alto_log = 112
        erros = self.erros.get(self.aba, [])
        alto_status = 22 + 18 * min(3, len(erros))
        rect = pygame.Rect(PX, y, PW, H - 8 - alto_log - alto_status - y)
        ed = self.editores.get(self.aba)
        if ed is not None:
            ed.desenhar(ui, rect, ent, livre=livre, dt=1 / 60)
        y = rect.bottom + 4
        ui.texto(PX + 4, y, self.status[0], 13, cor=self.status[1], negrito=True, sombra=False)
        y += 20
        for lin, msg, _ in erros[:3]:
            ui.texto(PX + 4, y, f"linha {lin}: {msg}"[:78], 12, cor=(255, 140, 130), sombra=False)
            y += 18
        # saída
        r = pygame.Rect(PX, H - 8 - alto_log, PW, alto_log)
        ui.retangulo(r, (18, 19, 25), borda=COR["borda"], raio=6)
        ui.texto(r.x + 8, r.y + 5, "SAÍDA", 11, cor=COR["fraco"], negrito=True, sombra=False)
        yy = r.y + 21
        for linha, tipo in list(self.loja.log)[-5:]:
            ui.texto(r.x + 8, yy, linha[:80], 12, cor=COR_LOG.get(tipo, COR["texto"]), sombra=False)
            yy += 17

    def _mundo(self, ui):
        loja = self.loja
        if loja.estado == "pronta":
            a = int(160 + 80 * math.sin(self.t * 4))
            ui.retangulo((MUNDO_W // 2 - 230, 330, 460, 44), (20, 22, 30, 215), raio=10)
            ui.texto(MUNDO_W // 2, 352, "Escreva o programa e aperte Executar", 18, ancora="center",
                     negrito=True, cor=(255, 255, a))
        msg, t = loja.aviso
        if t > 0:
            ui.retangulo((MUNDO_W // 2 - 250, 60, 500, 36), (90, 30, 30, 230), raio=8)
            ui.texto(MUNDO_W // 2, 78, msg, 15, ancora="center", negrito=True)

    def _caixa(self, ui, w, h):
        ui.retangulo((0, 0, W, H), (0, 0, 0, 120), raio=0, bloquear=True)
        r = pygame.Rect(MUNDO_W // 2 - w // 2 + 10, 150, w, h)
        ui.retangulo(r, COR["painel"], borda=COR["amarelo"], raio=12)
        return r

    def _vitoria(self, ui, ent):
        loja = self.loja
        final = loja.i == len(FASES) - 1
        r = self._caixa(ui, 480, 320)
        titulo = "A FRANQUIA ABRIU!" if final else "Fase concluída!"
        ui.texto(r.centerx, r.y + 36, titulo, 28, ancora="center", negrito=True, cor=COR["amarelo"])
        for k in range(3):
            estrela(ui, r.centerx - 60 + 60 * k, r.y + 92, 24, k < loja.estrelas)
        t = int(loja.tempo)
        linhas = [f"tempo {t // 60}:{t % 60:02d}   ·   vendas {loja.vendas}   ·   caixa ${loja.dinheiro}",
                  f"falhas tratadas: {loja.falhas}   ·   perguntas repetidas: {loja.repetidas}",
                  "trabalhando: " + "  ".join(f"{r.nome} {int(100 * r.aproveitamento())}%"
                                              for r in sorted(loja.robos(), key=lambda r: r.nome)[:4])]
        if final:
            linhas.append("Você programou a fábrica inteira com a AgentDSL!")
        for k, ln in enumerate(linhas):
            ui.texto(r.centerx, r.y + 140 + 24 * k, ln, 15, ancora="center", sombra=False)
        if final:
            if botao(ui, ent, (r.centerx - 90, r.bottom - 56, 180, 38), "Ver as fases", cor=(44, 112, 64)):
                self.mapa = True
        else:
            if botao(ui, ent, (r.centerx + 10, r.bottom - 56, 190, 38), "Próxima fase", cor=(44, 112, 64)):
                self.proxima_fase()
            if botao(ui, ent, (r.centerx - 200, r.bottom - 56, 190, 38), "Ficar nesta fase"):
                loja.estado = "jogando"
                loja.fase = dict(loja.fase, objetivo={"vendas": 10 ** 6})

    def _esgotado(self, ui, ent):
        loja = self.loja
        r = self._caixa(ui, 440, 220)
        ui.texto(r.centerx, r.y + 40, "O tempo acabou!", 26, ancora="center", negrito=True, cor=COR["vermelho"])
        txt, _ = loja.resumo_objetivo()
        ui.texto(r.centerx, r.y + 90, txt, 16, ancora="center", sombra=False)
        ui.texto(r.centerx, r.y + 116, "Dica: deixe todos os robôs trabalhando ao mesmo tempo.", 14, ancora="center",
                 cor=COR["fraco"], sombra=False)
        if botao(ui, ent, (r.centerx - 90, r.bottom - 56, 180, 38), "Tentar de novo", cor=(44, 112, 64)):
            textos = {a: e.texto for a, e in self.editores.items()}
            self.abrir_fase(loja.i)
            for a, txt in textos.items():
                self.editores[a].definir_texto(txt)

    def _tela_fases(self, ui, ent, inicial):
        prog = self.loja.progresso
        ui.retangulo((0, 0, W, H), (16, 18, 26) if inicial else (10, 12, 18, 235), raio=0, bloquear=True)
        ui.texto(W // 2, 70, "Fábrica de Sorvete", 44, ancora="center", negrito=True, cor=(255, 214, 120))
        ui.texto(W // 2, 116, "Programe os robôs com a AgentDSL. Cada fase ensina uma parte da linguagem.", 17,
                 ancora="center", cor=COR["fraco"], sombra=False)
        cw, ch, gap = 292, 104, 12
        x0 = W // 2 - (4 * cw + 3 * gap) // 2
        for i, f in enumerate(FASES):
            cx, cy = x0 + (i % 4) * (cw + gap), 146 + (i // 4) * (ch + gap)
            r = pygame.Rect(cx, cy, cw, ch)
            liberada = i <= prog["liberada"]
            sobre = liberada and r.collidepoint(ent.mouse_tela)
            cor = (46, 52, 70) if sobre else ((34, 38, 52) if liberada else (26, 27, 33))
            ui.retangulo(r, cor, borda=COR["amarelo"] if sobre else COR["borda"], raio=10)
            ui.texto(cx + 16, cy + 14, f"FASE {i + 1}", 12, cor=COR["amarelo"] if liberada else (110, 110, 120),
                     negrito=True, sombra=False)
            ui.texto(cx + 16, cy + 32, f["titulo"], 17 if len(f["titulo"]) > 24 else 19, negrito=True,
                     cor=COR["texto"] if liberada else (110, 110, 120), sombra=False)
            ui.texto(cx + 16, cy + 58, texto_objetivo(f) + (f"   ·   {f['robos']} robôs" if f["robos"] > 1 else ""),
                     13, cor=COR["fraco"], sombra=False)
            n = prog["estrelas"].get(str(i), 0)
            for k in range(3):
                estrela(ui, cx + cw - 70 + 24 * k, cy + 22, 9, k < n)
            if not liberada:
                ui.texto(cx + 16, cy + 80, "bloqueada: termine a anterior", 12, cor=(110, 110, 120), sombra=False)
            elif sobre:
                ui.texto(cx + 16, cy + 80, "clique para jogar", 12, cor=COR["verde"], negrito=True, sombra=False)
            if sobre and ent.clicou(1):
                ent.consumir_clique()
                self.abrir_fase(i)
                return
        y = 146 + ((len(FASES) + 3) // 4) * (ch + gap) + 2
        prox = min(prog["liberada"], len(FASES) - 1)
        if botao(ui, ent, (W // 2 - 110, y, 220, 44), f"Jogar a fase {prox + 1}", cor=(44, 112, 64), tamanho=17):
            self.abrir_fase(prox)
        if not inicial and botao(ui, ent, (W // 2 + 130, y, 120, 44), "Voltar", tamanho=15):
            self.mapa = False
        ui.texto(W // 2, H - 22, "Ctrl+Enter executa · Esc abre as fases · demo: python demo_sorveteria.py", 13,
                 ancora="center", cor=(110, 115, 135), sombra=False)
