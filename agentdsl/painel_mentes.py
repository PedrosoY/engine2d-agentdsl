"""Painel "Mentes dos agentes" (F2 em qualquer jogo com ServicoAgentes).

Mostra, para o agente escolhido, o que se passa na cabeça dele neste quadro:

* PERCEBE   — crenças que o jogo coloca e tira (percepções): é assim que ele vê o mundo;
* ACREDITA  — crenças próprias (iniciais, +b / -+b dos planos) e as que outro agente CONTOU (com a origem);
* EVENTOS   — o que está na fila esperando um plano (+b, -b, +!g, -!g);
* INTENÇÕES — no modo com intenções: a pilha de cada intenção, o objetivo de cada quadro, as ações do plano
  (a atual em destaque), as variáveis ligadas e se ela está esperando uma ação terminar;
* PENSOU    — os últimos passos do raciocínio (plano escolhido, falhas, mensagens recebidas).

Escolha o agente pelas abas do painel ou clicando no personagem no mundo.
"""
from __future__ import annotations

from .interpretador import formatar_crenca, formatar_valor

COR = {"fundo": (16, 18, 26, 238), "borda": (90, 100, 130), "titulo": (255, 214, 110), "secao": (120, 175, 255),
       "texto": (226, 230, 240), "fraco": (140, 148, 168), "percebe": (140, 230, 160), "contou": (215, 170, 255),
       "atual": (255, 220, 90), "espera": (250, 170, 90), "erro": (255, 120, 110)}


class PainelMentes:
    def __init__(self, servico):
        self.srv = servico
        self.visivel = False
        self.selecionado: str | None = None
        self.area = None               # (x, y, w, h); None = coluna à esquerda da tela
        self.max_abas = 14

    # --- utilidades de desenho ---------------------------------------------------------------------
    @staticmethod
    def _cortar(ui, txt, tam, largura, negrito=False):
        f = ui.fonte(tam, negrito)
        if f.size(txt)[0] <= largura:
            return txt
        while txt and f.size(txt + "...")[0] > largura:
            txt = txt[:-1]
        return txt + "..."

    def _partes_quebradas(self, ui, partes, x, y, largura, tam=12, max_linhas=3):
        """Desenha pedaços coloridos em sequência, quebrando a linha quando não cabe."""
        cx, linhas = x, 1
        for txt, cor, negrito in partes:
            w = ui.fonte(tam, negrito).size(txt)[0]
            if cx + w > x + largura and cx > x:
                linhas += 1
                if linhas > max_linhas:
                    ui.texto(cx, y, "...", tam, cor=COR["fraco"], sombra=False)
                    return y + 16
                cx, y = x + 14, y + 15
            ui.texto(cx, y, txt, tam, cor=cor, negrito=negrito, sombra=False)
            cx += w
        return y + 16

    # --- escolha do agente ---------------------------------------------------------------------------
    def _agentes(self):
        sis = getattr(self.srv, "sis", None)
        return [a for a in sis.todos() if a.vivo] if sis is not None else []

    def _clique_no_mundo(self, ui, agentes):
        ent = ui.motor.entrada
        if not ent.clicou(1) or ui.mouse_sobre_ui():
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
            self.selecionado = melhor.nome
            ent.consumir_clique()

    # --- desenho -------------------------------------------------------------------------------------
    def desenhar(self, ui):
        agentes = self._agentes()
        x, y, w, h = self.area or (8, 8, 380, ui.altura - 16)
        self._clique_no_mundo(ui, agentes)
        ui.retangulo((x, y, w, h), COR["fundo"], borda=COR["borda"], raio=8, bloquear=True)
        ui.texto(x + 10, y + 8, "MENTES DOS AGENTES", 13, cor=COR["titulo"], negrito=True, sombra=False)
        ui.texto(x + w - 10, y + 9, "F2 fecha", 11, ancora="topright", cor=COR["fraco"], sombra=False)
        if not agentes:
            ui.texto(x + 10, y + 34, "Nenhum agente rodando.", 13, cor=COR["fraco"], sombra=False)
            return
        nomes = [a.nome for a in agentes]
        if self.selecionado not in nomes:
            self.selecionado = nomes[0]
        # abas
        cx, cy = x + 8, y + 30
        for nome in nomes[:self.max_abas]:
            tw = ui.fonte(12, True).size(nome)[0] + 14
            if cx + tw > x + w - 8:
                cx, cy = x + 8, cy + 25
            if ui.botao((cx, cy, tw, 21), nome, tamanho_texto=12, selecionado=nome == self.selecionado):
                self.selecionado = nome
            cx += tw + 4
        if len(nomes) > self.max_abas:
            ui.texto(cx, cy + 4, f"+{len(nomes) - self.max_abas} (clique no personagem)", 11, cor=COR["fraco"],
                     sombra=False)
        ag = next(a for a in agentes if a.nome == self.selecionado)
        self._destacar_no_mundo(ui, ag)
        self._mente(ui, ag, x + 10, cy + 30, w - 20, y + h - 8)

    def _destacar_no_mundo(self, ui, ag):
        corpo = getattr(ag, "corpo", None)
        if corpo is None or corpo.gameobject is None or corpo.gameobject.destruido:
            return
        sx, sy = ui.mundo_para_tela(corpo.transform.x, corpo.transform.y)
        ui.circulo((sx, sy), 34, (255, 214, 110, 200), largura=2)

    def _secao(self, ui, x, y, titulo, extra=""):
        ui.texto(x, y, titulo, 12, cor=COR["secao"], negrito=True, sombra=False)
        if extra:
            ui.texto(x + ui.fonte(12, True).size(titulo)[0] + 8, y + 1, extra, 11, cor=COR["fraco"], sombra=False)
        return y + 17

    def _mente(self, ui, ag, x, y, w, fundo):
        sis = ag.sistema
        modelo = f"segue o modelo {ag.modelo}" if ag.decl.eh_modelo else "agente único"
        ui.texto(x, y, ag.nome, 16, cor=COR["texto"], negrito=True, sombra=False)
        ui.texto(x + ui.fonte(16, True).size(ag.nome)[0] + 8, y + 3, modelo, 11, cor=COR["fraco"], sombra=False)
        y += 24
        percepcoes = getattr(self.srv, "nomes_percepcoes", set())
        perc = sorted((c for c in ag.crencas if c[0] in percepcoes and c not in ag.origens), key=formatar_crenca)
        proprias = sorted((c for c in ag.crencas if c not in perc), key=formatar_crenca)

        y = self._secao(ui, x, y, "PERCEBE", "o mundo, visto pelo jogo")
        y = self._lista(ui, [(formatar_crenca(c), COR["percebe"], "") for c in perc], x, y, w, fundo, 6)
        y = self._secao(ui, x, y + 2, "ACREDITA", "crenças próprias e o que contaram")
        itens = [(formatar_crenca(c), COR["contou"] if c in ag.origens else COR["texto"],
                  f"<- {ag.origens[c]}" if c in ag.origens else "") for c in proprias]
        y = self._lista(ui, itens, x, y, w, fundo, 6)
        fila = [f"{op}{formatar_crenca(c)}" for op, c in list(ag.fila)[:4]]
        y = self._secao(ui, x, y + 2, "EVENTOS NA FILA", f"{len(ag.fila)}" if ag.fila else "vazia")
        if fila:
            y = self._lista(ui, [(e, COR["atual"], "") for e in fila], x, y, w, fundo, 4)
        if sis.intencoes:
            y = self._intencoes(ui, ag, x, y + 2, w, fundo)
        if y < fundo - 30:
            y = self._secao(ui, x, y + 2, "PENSOU", "últimos passos")
            for linha in list(ag.log)[-8:]:
                if y > fundo - 14:
                    break
                cor = COR["erro"] if ("ERRO" in linha or "falhou" in linha or "nenhum plano" in linha) else \
                    COR["contou"] if any(v in linha for v in ("contou", "pediu", "desmentiu")) else COR["fraco"]
                ui.texto(x + 4, y, self._cortar(ui, linha, 11, w - 6), 11, cor=cor, sombra=False)
                y += 14

    def _lista(self, ui, itens, x, y, w, fundo, maximo):
        if not itens:
            ui.texto(x + 4, y, "(nada)", 11, cor=COR["fraco"], sombra=False)
            return y + 15
        for txt, cor, extra in itens[:maximo]:
            if y > fundo - 14:
                return y
            ew = ui.fonte(11).size(extra)[0] + 8 if extra else 0
            ui.texto(x + 4, y, self._cortar(ui, txt, 12, w - 8 - ew), 12, cor=cor, sombra=False)
            if extra:
                ui.texto(x + w, y + 1, extra, 11, ancora="topright", cor=COR["contou"], sombra=False)
            y += 15
        if len(itens) > maximo:
            ui.texto(x + 4, y, f"... e mais {len(itens) - maximo}", 11, cor=COR["fraco"], sombra=False)
            y += 14
        return y

    def _intencoes(self, ui, ag, x, y, w, fundo):
        y = self._secao(ui, x, y, "INTENÇÕES", f"{len(ag.intencoes)}" + (" (uma por vez, em ordem)"
                                                                          if len(ag.intencoes) > 1 else ""))
        if not ag.intencoes:
            ui.texto(x + 4, y, "(nenhuma: o agente está parado)", 11, cor=COR["fraco"], sombra=False)
            return y + 15
        for k, it in enumerate(ag.intencoes[:3]):
            if y > fundo - 40:
                break
            estado = ("esperando a ação terminar" if it.espera is not None else "rodando") if k == 0 else "na fila"
            ui.texto(x + 4, y, f"intenção {k + 1}", 12, cor=COR["texto"], negrito=True, sombra=False)
            ui.texto(x + 78, y + 1, estado, 11, cor=COR["espera"] if it.espera is not None else COR["fraco"],
                     sombra=False)
            y += 15
            quadros = it.quadros if k == 0 else it.quadros[-1:]
            for nivel, q in enumerate(quadros[-3:]):
                if y > fundo - 30:
                    break
                objetivo = q.objetivos[-1] if q.objetivos else None
                rotulo = f"{objetivo[0]}{formatar_crenca((objetivo[1], objetivo[2]))}" if objetivo else "reação"
                topo = q is it.quadros[-1]
                atual = (q.i - 1 if it.espera is not None else q.i) if topo and k == 0 else q.i - 1
                partes = [(f"{'  ' * nivel}{rotulo}: ", COR["secao"], True)]
                for j, a in enumerate(q.acoes):
                    sep = "" if j == len(q.acoes) - 1 else "; "
                    if j == atual:
                        partes.append((f"[{a}]", COR["atual"], True))
                        partes.append((sep, COR["fraco"], False))
                    else:
                        partes.append((f"{a}{sep}", COR["fraco"] if j < atual else COR["texto"], False))
                y = self._partes_quebradas(ui, partes, x + 8, y, w - 10)
                if topo and q.s:
                    vars_ = ", ".join(f"{n} = {formatar_valor(v)}" for n, v in q.s.items() if not n.startswith("_"))
                    if vars_:
                        ui.texto(x + 22, y, self._cortar(ui, vars_, 11, w - 26), 11, cor=COR["fraco"],
                                 sombra=False)
                        y += 14
        return y
