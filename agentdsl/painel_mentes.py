"""Painel "Mentes dos agentes" (F2 em qualquer jogo com ServicoAgentes).

Uma janela que se arrasta pelo título, muda de tamanho pelo canto de baixo e rola com a roda do mouse.
Para o agente escolhido, mostra em português simples o que se passa na cabeça dele agora:

* CRENÇAS             — tudo o que ele acredita, separado pela origem:
    vê (percepções que o jogo coloca e tira), guardou (iniciais e +b dos planos) e
    contaram (o que outro agente mandou com contar, e quem mandou);
* O QUE ELE DEDUZ     — crenças das regras  :- ;
* O QUE ESTÁ FAZENDO  — cada intenção: a cadeia de objetivos, a ação de agora e as próximas;
* ÚLTIMOS PENSAMENTOS — planos escolhidos, recados, falhas (o mais novo em cima).

Cada seção recolhe e abre clicando no título (a setinha mostra o estado), para esconder o que não
interessa naquela hora; a escolha vale para todos os agentes.
A aba "Todos" resume os agentes, um por linha. Escolha o agente pelas abas ou clicando no personagem.
O jogo pode explicar as próprias crenças com ``painel.legendas = {"nome": "frase curta"}``.
"""
from __future__ import annotations

import re

import pygame

from .interpretador import avaliar, formatar_crenca, formatar_valor

COR = {"fundo": (18, 20, 30, 245), "barra": (40, 46, 70), "borda": (110, 122, 160), "titulo": (255, 214, 110),
       "secao": (120, 175, 255), "texto": (230, 233, 242), "fraco": (150, 156, 176), "ve": (140, 230, 160),
       "sabe": (230, 233, 242), "contou": (215, 170, 255), "atual": (255, 220, 90), "espera": (250, 170, 90),
       "erro": (255, 120, 110), "linha": (50, 56, 80), "deduz": (120, 220, 235)}
TITULO_H = 28
MIN_W, MIN_H = 300, 220


def _juntar(args) -> str:
    return ", ".join(formatar_valor(a) for a in args)


class PainelMentes:
    def __init__(self, servico):
        self.srv = servico
        self.visivel = False
        self.selecionado: str | None = None      # nome do agente; "*" = aba Todos
        self.area = None               # (x, y, w, h); None = coluna à esquerda da tela
        self.legendas: dict[str, str] = {}
        self.rolagem = 0
        self._altura_conteudo = 0
        self._arrasto = None           # ("mover" | "tamanho", dx, dy)
        self.movido = False            # o usuário arrastou ou mudou o tamanho
        self.fechadas: set[str] = set()  # seções recolhidas (clique no título); vale para todos os agentes

    # --- janela --------------------------------------------------------------------------------------
    def _janela(self, ui):
        tw, th = ui.largura, ui.altura
        x, y, w, h = self.area or (8, 8, 400, th - 16)
        w, h = max(MIN_W, min(w, tw)), max(MIN_H, min(h, th))
        x, y = max(0, min(x, tw - 60)), max(0, min(y, th - TITULO_H))
        self.area = (x, y, w, h)
        return x, y, w, h

    def _mouse_janela(self, ui, x, y, w, h):
        """Arrastar pelo título, redimensionar pelo canto, rolar com a roda."""
        ent = ui.motor.entrada
        mx, my = ent.mouse_tela
        dentro = x <= mx <= x + w and y <= my <= y + h
        if ent.clicou(1) and dentro and not ent.clique_consumido:
            if y <= my <= y + TITULO_H and mx < x + w - 30:
                self._arrasto = ("mover", mx - x, my - y)
                ent.consumir_clique()
            elif mx >= x + w - 16 and my >= y + h - 16:
                self._arrasto = ("tamanho", x + w - mx, y + h - my)
                ent.consumir_clique()
        if self._arrasto is not None:
            self.movido = True             # o jogo não reposiciona mais a janela sozinho
            if not ent.mouse_pressionado(1):
                self._arrasto = None
            elif self._arrasto[0] == "mover":
                self.area = (mx - self._arrasto[1], my - self._arrasto[2], w, h)
            else:
                self.area = (x, y, mx + self._arrasto[1] - x, my + self._arrasto[2] - y)
        if dentro and ent.roda:
            self.rolagem -= ent.roda * 40
            ent.roda = 0

    @staticmethod
    def _guarda_crencas(ag) -> bool:
        """O programa tem algum +crença / -+crença nos planos?"""
        try:
            planos = [p for lista in ag.planos.values() for p in lista]
        except Exception:
            planos = getattr(getattr(ag, "decl", None), "planos", [])
        return any(type(a).__name__ == "AcaoCrenca" and "+" in a.op for p in planos for a in p.acoes)

    # --- escolha do agente ---------------------------------------------------------------------------
    def _agentes(self):
        sis = getattr(self.srv, "sis", None)
        return [a for a in sis.todos() if a.vivo] if sis is not None else []

    def _clique_no_mundo(self, ui, agentes):
        ent = ui.motor.entrada
        if not ent.clicou(1) or ui.mouse_sobre_ui() or ent.clique_consumido:
            return
        mx, my = ent.mouse_tela
        melhor, dist = None, 46.0
        for ag in agentes:
            corpo = getattr(ag, "corpo", None)
            if corpo is None or corpo.gameobject is None or corpo.gameobject.destruido:
                continue
            sx, sy = ui.mundo_para_tela(corpo.transform.x, corpo.transform.y)
            d = ((sx - mx) ** 2 + (sy - my) ** 2) ** 0.5
            if d < dist:
                melhor, dist = ag, d
        if melhor is not None:
            self._escolher(melhor.nome)
            ent.consumir_clique()

    def _escolher(self, nome):
        if nome != self.selecionado:
            self.selecionado, self.rolagem = nome, 0

    # --- desenho -------------------------------------------------------------------------------------
    def desenhar(self, ui):
        agentes = self._agentes()
        x, y, w, h = self._janela(ui)
        self._mouse_janela(ui, x, y, w, h)
        x, y, w, h = self._janela(ui)
        self._clique_no_mundo(ui, agentes)
        ui.retangulo((x, y, w, h), COR["fundo"], borda=COR["borda"], raio=8, bloquear=True)
        ui.retangulo((x, y, w, TITULO_H), COR["barra"], raio=8)
        ui.texto(x + 10, y + 6, "MENTES DOS AGENTES", 14, cor=COR["titulo"], negrito=True, sombra=False)
        ui.texto(x + w - 36, y + 8, "arraste aqui  ·  F2", 11, ancora="topright", cor=COR["fraco"], sombra=False)
        if ui.botao((x + w - 28, y + 4, 22, 20), "x", tamanho_texto=13):
            self.visivel = False
            return
        for k in range(3):                                  # alça de redimensionar
            ui.linha((x + w - 4 - 4 * k, y + h - 3), (x + w - 3, y + h - 4 - 4 * k), COR["fraco"])
        if not agentes:
            ui.texto(x + 12, y + TITULO_H + 10, "Nenhum agente rodando.", 14, cor=COR["fraco"], sombra=False)
            return
        nomes = [a.nome for a in agentes]
        if self.selecionado != "*" and self.selecionado not in nomes:
            self.selecionado = nomes[0]
        cy = self._abas(ui, nomes, x, y + TITULO_H + 6, w)
        topo, fundo = cy + 4, y + h - 6
        ui.linha((x + 6, topo - 2), (x + w - 6, topo - 2), COR["linha"])
        sup = ui.surface
        clip_antigo = sup.get_clip()
        sup.set_clip(pygame.Rect(x + 2, topo, w - 4, fundo - topo))
        self.rolagem = max(0, min(self.rolagem, max(0, self._altura_conteudo - (fundo - topo) + 10)))
        y0 = topo + 4 - self.rolagem
        if self.selecionado == "*":
            yf = self._todos(ui, agentes, x + 12, y0, w - 28)
        else:
            ag = next(a for a in agentes if a.nome == self.selecionado)
            self._destacar_no_mundo(ui, ag, sup, clip_antigo)
            yf = self._mente(ui, ag, x + 12, y0, w - 28)
        sup.set_clip(clip_antigo)
        self._altura_conteudo = yf - y0
        if self._altura_conteudo > fundo - topo:              # barra de rolagem
            frac = (fundo - topo) / self._altura_conteudo
            pos = self.rolagem / self._altura_conteudo
            bh = max(20, int((fundo - topo) * frac))
            ui.retangulo((x + w - 8, topo + int((fundo - topo) * pos), 4, bh), COR["borda"], raio=2)

    def _abas(self, ui, nomes, x, y, w):
        cx, cy = x + 8, y
        for nome in ["*"] + nomes:
            rotulo = "Todos" if nome == "*" else nome
            tw = ui.fonte(13, True).size(rotulo)[0] + 16
            if cx + tw > x + w - 8:
                cx, cy = x + 8, cy + 27
            if ui.botao((cx, cy, tw, 23), rotulo, tamanho_texto=13, selecionado=nome == self.selecionado):
                self._escolher(nome)
            cx += tw + 4
        return cy + 28

    def _destacar_no_mundo(self, ui, ag, sup, clip):
        corpo = getattr(ag, "corpo", None)
        if corpo is None or corpo.gameobject is None or corpo.gameobject.destruido:
            return
        atual = sup.get_clip()
        sup.set_clip(clip)
        sx, sy = ui.mundo_para_tela(corpo.transform.x, corpo.transform.y)
        ui.circulo((sx, sy), 34, (255, 214, 110, 200), largura=2)
        sup.set_clip(atual)

    # --- texto ---------------------------------------------------------------------------------------
    def _quebrar(self, ui, txt, tam, largura, negrito=False):
        f = ui.fonte(tam, negrito)
        if f.size(txt)[0] <= largura:
            return [txt]
        linhas, atual = [], ""
        for pedaco in re.split(r"(?<=[ ,;])", txt):
            if atual and f.size(atual + pedaco)[0] > largura:
                linhas.append(atual.rstrip())
                atual = "   " + pedaco
            else:
                atual += pedaco
        return linhas + [atual] if atual else linhas

    def _linha(self, ui, x, y, w, txt, cor, tam=13, negrito=False, recuo=0):
        for t in self._quebrar(ui, txt, tam, w - recuo, negrito):
            ui.texto(x + recuo, y, t, tam, cor=cor, negrito=negrito, sombra=False)
            y += tam + 4
        return y

    def _secao(self, ui, x, y, w, titulo, explica="", chave=None):
        """Título de seção. Com ``chave`` vira uma seção recolhível: a setinha e o título abrem e fecham.
        Devolve (y, aberta); sem chave a seção está sempre aberta."""
        y += 6
        aberta = chave is None or chave not in self.fechadas
        tx = x
        if chave is not None:
            ent = ui.motor.entrada
            mx, my = ent.mouse_tela
            sobre = x - 6 <= mx <= x + w and y - 3 <= my < y + 19 and ui.surface.get_clip().collidepoint(mx, my)
            if sobre:
                ui.retangulo((x - 6, y - 3, w + 6, 22), (40, 46, 70, 160), raio=4)
                if ent.clicou(1) and not ent.clique_consumido:
                    self.fechadas.symmetric_difference_update({chave})
                    aberta = not aberta
                    ent.consumir_clique()
            cx, cy = x + 5, y + 8
            seta = ([(cx - 5, cy - 3), (cx + 5, cy - 3), (cx, cy + 3)] if aberta    # aberta: aponta para baixo
                    else [(cx - 3, cy - 5), (cx + 3, cy), (cx - 3, cy + 5)])           # fechada: para o lado
            pygame.draw.polygon(ui.surface, COR["secao"], seta)
            tx = x + 15
        ui.texto(tx, y, titulo, 13, cor=COR["secao"], negrito=True, sombra=False)
        if explica:
            ui.texto(tx + ui.fonte(13, True).size(titulo)[0] + 8, y + 2, explica, 11, cor=COR["fraco"], sombra=False)
        ui.linha((x, y + 18), (x + w, y + 18), COR["linha"])
        return y + 22, aberta

    def _origem(self, ui, x, y, w, rotulo, explica, cor):
        """Subtítulo dentro de CRENÇAS: de onde veio a crença (vê / guardou / contaram)."""
        y += 2
        ui.texto(x, y, rotulo, 12, cor=cor, negrito=True, sombra=False)
        ui.texto(x + ui.fonte(12, True).size(rotulo)[0] + 6, y + 1, explica, 11, cor=COR["fraco"], sombra=False)
        return y + 17

    def _agrupar(self, crencas):
        """Junta crenças com o mesmo nome: esperando(3), esperando(4) -> 'esperando: 3, 4'."""
        grupos: dict[tuple, list] = {}
        for nome, args in sorted(crencas, key=formatar_crenca):
            grupos.setdefault((nome, len(args)), []).append(args)
        linhas = []
        for (nome, ar), lista in grupos.items():
            leg = self.legendas.get(nome)
            if ar == 0:
                linhas.append(f"{nome}" + (f" ({leg})" if leg else ""))
                continue
            valores = [_juntar(a) for a in lista]
            if len(valores) > 5:
                valores = valores[:5] + [f"+{len(valores) - 5}"]
            sep = ", " if ar == 1 else "  |  "
            cab = f"{nome}" + (f" ({leg})" if leg else "")
            linhas.append(f"{cab}: {sep.join(valores)}")
        return linhas

    # --- uma mente -----------------------------------------------------------------------------------
    def _mente(self, ui, ag, x, y, w):
        modelo = f"segue o modelo {ag.modelo}" if ag.decl.eh_modelo else "agente único"
        ui.texto(x, y, ag.nome, 18, cor=COR["texto"], negrito=True, sombra=False)
        ui.texto(x + ui.fonte(18, True).size(ag.nome)[0] + 10, y + 5, modelo, 12, cor=COR["fraco"], sombra=False)
        y += 28
        percepcoes = getattr(self.srv, "nomes_percepcoes", set())
        ve = [c for c in ag.crencas if c[0] in percepcoes and c not in ag.origens]
        contaram = [c for c in ag.crencas if c in ag.origens]
        sabe = [c for c in ag.crencas if c not in ve and c not in ag.origens]

        try:
            iniciais = {(c.nome, tuple(avaliar(a, {}) for a in c.args)) for c in ag.decl.crencas}
        except Exception:
            iniciais = set()
        fixas = [c for c in sabe if c in iniciais]
        sabe = [c for c in sabe if c not in iniciais]

        # todas as crenças numa seção só, separadas pela origem: assim fica claro que o que ele VÊ e o que
        # CONTARAM também são crenças (não existe "robô sem crenças" só porque ele não guardou nada)
        y, aberta = self._secao(ui, x, y, w, f"CRENÇAS ({len(ag.crencas)})", "tudo o que ele acredita agora",
                                "crencas")
        if aberta:
            y = self._crencas(ui, ag, x, y, w, ve, sabe, fixas, contaram)
        if getattr(ag, "regras", None):
            y, aberta = self._secao(ui, x, y, w, "O QUE ELE DEDUZ", "regras  :-  (ninguém contou: ele concluiu)",
                                    "deduz")
            if aberta:
                try:
                    deduz = ag.deducoes()
                except Exception:
                    deduz = []
                for t in self._agrupar(deduz) or ["(nada, agora)"]:
                    y = self._linha(ui, x, y, w, t, COR["deduz"])
        if ag.sistema.intencoes:
            y = self._fazendo(ui, ag, x, y, w)
        if ag.fila:
            y, aberta = self._secao(ui, x, y, w, "PARA PENSAR", f"{len(ag.fila)} evento(s) esperando um plano",
                                    "fila")
            if aberta:
                for op, c in list(ag.fila)[:4]:
                    y = self._linha(ui, x, y, w, f"{op}{formatar_crenca(c)}", COR["atual"])
        y, aberta = self._secao(ui, x, y, w, "ÚLTIMOS PENSAMENTOS", "o mais novo em cima", "log")
        if aberta:
            for linha in reversed(list(ag.log)):
                txt, cor = self._humanizar(linha)
                y = self._linha(ui, x, y, w, txt, cor, tam=12)
        return y + 8

    def _crencas(self, ui, ag, x, y, w, ve, sabe, fixas, contaram):
        y = self._origem(ui, x, y, w, "vê", "o jogo mostra o mundo para ele", COR["ve"])
        for t in self._agrupar(ve) or ["(nada)"]:
            y = self._linha(ui, x, y, w, t, COR["ve"], recuo=10)
        if sabe or fixas:
            y = self._origem(ui, x, y, w, "guardou", "o programa fez +crença", COR["sabe"])
            for t in self._agrupar(sabe):
                y = self._linha(ui, x, y, w, t, COR["sabe"], recuo=10)
            if fixas:
                nomes: dict[str, int] = {}
                for nome, _ in fixas:
                    nomes[nome] = nomes.get(nome, 0) + 1
                resumo = ", ".join(n if k == 1 else f"{n} ({k})" for n, k in nomes.items())
                y = self._linha(ui, x, y, w, f"desde o início: {resumo}", COR["fraco"], tam=12, recuo=10)
        elif self._guarda_crencas(ag):
            y = self._origem(ui, x, y, w, "guardou", "nada agora: ele guarda e esquece enquanto trabalha",
                             COR["sabe"])
        if contaram:
            y = self._origem(ui, x, y, w, "contaram", "outro robô mandou (contar ou consultar)", COR["contou"])
            por_quem: dict[str, list] = {}
            for c in contaram:
                por_quem.setdefault(ag.origens[c], []).append(c)
            for quem in sorted(por_quem):
                for t in self._agrupar(por_quem[quem]):
                    y = self._linha(ui, x, y, w, f"{quem} contou  {t}", COR["contou"], recuo=10)
        return y

    @classmethod
    def _humanizar(cls, linha):
        m = re.match(r"(.*) \((\d+) vezes\)$", linha)
        if m:
            txt, cor = cls._humanizar_uma(m.group(1))
            return f"{txt}  ({m.group(2)} vezes)", cor
        return cls._humanizar_uma(linha)

    @staticmethod
    def _humanizar_uma(linha):
        m = re.match(r"([+-]!?)(.*) -> plano linha (\d+)$", linha)
        if m:
            op, ev, ln = m.groups()
            if op == "+!":
                return f"quer !{ev}  → usa o plano da linha {ln}", COR["texto"]
            if op == "-!":
                return f"!{ev} falhou  → plano de recuperação (linha {ln})", COR["espera"]
            return f"notou {op}{ev}  → reage com o plano da linha {ln}", COR["texto"]
        if "nenhum plano aplicável" in linha:
            return linha.replace("nenhum plano aplicável para", "não achou plano que sirva para"), COR["erro"]
        if "ERRO" in linha or "falhou" in linha:
            return linha, COR["erro"]
        if "desistiu" in linha or "enquanto" in linha:
            return linha.replace("deixou de valer", "deixou de valer: reconsiderou"), COR["espera"]
        if any(v in linha for v in ("contou", "pediu", "desmentiu", "consultou", "respondeu", "não sabe")):
            return linha, COR["contou"]
        return linha, COR["fraco"]

    def _fazendo(self, ui, ag, x, y, w):
        n = len(ag.intencoes)
        y, aberta = self._secao(ui, x, y, w, "O QUE ESTÁ FAZENDO",
                                "parado" if not n else ("1 tarefa" if n == 1 else f"{n} tarefas ao mesmo tempo"),
                                "fazendo")
        if not aberta:
            return y
        if not n:
            return self._linha(ui, x, y, w, "(nenhuma intenção: esperando algo acontecer)", COR["fraco"])
        mental = getattr(type(ag), "_acao_mental", None)
        for k, it in enumerate(ag.intencoes[:4]):
            if not it.quadros:
                continue
            q = it.quadros[-1]
            atual = q.i - 1 if it.espera is not None else q.i
            acao = q.acoes[atual] if 0 <= atual < len(q.acoes) else None
            if k == 0:
                estado = "esperando a ação terminar" if it.espera is not None else "pensando"
            elif acao is not None and mental is not None and not mental(acao):
                estado = "espera a vez (a próxima ação usa o corpo)"
            else:
                estado = "em paralelo (só pensa, não usa o corpo)"
            objs = [o for qq in it.quadros for o in qq.objetivos[-1:]]
            cadeia = " → ".join(f"{o[0]}{formatar_crenca((o[1], o[2]))}" for o in objs[-4:])
            g = getattr(it, "gatilho", None)
            if g and g[0] in ("+", "-"):
                cadeia = f"reage a {g[0]}{formatar_crenca((g[1], g[2]))}" + (f" → {cadeia}" if cadeia else "")
            cadeia = cadeia or "reação a um evento"
            ui.texto(x, y, f"{k + 1}.", 13, cor=COR["titulo"], negrito=True, sombra=False)
            y = self._linha(ui, x, y, w, cadeia, COR["secao"], negrito=True, recuo=20)
            y = self._linha(ui, x, y, w, estado, COR["espera"] if it.espera is not None else COR["fraco"],
                            tam=12, recuo=20)
            if acao is not None:
                y = self._linha(ui, x, y, w, f"agora: {acao}", COR["atual"], negrito=True, recuo=20)
            proximas = [str(a) for a in q.acoes[atual + 1:atual + 4]]
            if proximas:
                y = self._linha(ui, x, y, w, "depois: " + "; ".join(proximas), COR["texto"], tam=12, recuo=20)
            vars_ = ", ".join(f"{nm} = {formatar_valor(v)}" for nm, v in q.s.items() if not nm.startswith("_"))
            if vars_:
                y = self._linha(ui, x, y, w, "variáveis: " + vars_, COR["fraco"], tam=12, recuo=20)
            y += 4
        if n > 4:
            y = self._linha(ui, x, y, w, f"... e mais {n - 4}", COR["fraco"], tam=12)
        return y

    # --- aba Todos -----------------------------------------------------------------------------------
    def _todos(self, ui, agentes, x, y, w):
        y, _ = self._secao(ui, x, y, w, "TODOS OS AGENTES", "clique numa linha para abrir a mente")
        ent = ui.motor.entrada
        for ag in agentes:
            topo = y
            ui.texto(x, y, ag.nome, 14, cor=COR["titulo"], negrito=True, sombra=False)
            y += 19
            fazendo = "parado"
            if ag.intencoes and ag.intencoes[0].quadros:
                it = ag.intencoes[0]
                q = it.quadros[-1]
                atual = q.i - 1 if it.espera is not None else q.i
                if 0 <= atual < len(q.acoes):
                    fazendo = str(q.acoes[atual])
                obj = next((qq.objetivos[-1] for qq in reversed(it.quadros) if qq.objetivos), None)
                if obj:
                    fazendo = f"{obj[0]}{formatar_crenca((obj[1], obj[2]))}: {fazendo}"
            y = self._linha(ui, x, y, w, f"fazendo: {fazendo}", COR["atual"], tam=12, recuo=10)
            percepcoes = getattr(self.srv, "nomes_percepcoes", set())
            nv = sum(1 for c in ag.crencas if c[0] in percepcoes and c not in ag.origens)
            nc = sum(1 for c in ag.crencas if c in ag.origens)
            y = self._linha(ui, x, y, w, f"vê {nv} · sabe {len(ag.crencas) - nv - nc} · contaram {nc} · "
                            f"{len(ag.intencoes)} tarefa(s)", COR["fraco"], tam=12, recuo=10)
            recado = next((l for l in reversed(ag.log) if any(v in l for v in ("contou", "pediu", "desmentiu"))),
                          None)
            if recado:
                y = self._linha(ui, x, y, w, f"último recado: {recado}", COR["contou"], tam=12, recuo=10)
            mx, my = ent.mouse_tela
            if ent.clicou(1) and not ent.clique_consumido and x - 6 <= mx <= x + w and topo <= my < y:
                ui_clip = ui.surface.get_clip()
                if ui_clip.collidepoint(mx, my):
                    self._escolher(ag.nome)
                    ent.consumir_clique()
            y += 6
            ui.linha((x, y - 3), (x + w, y - 3), COR["linha"])
        return y + 8
