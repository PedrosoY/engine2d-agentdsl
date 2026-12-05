"""A loja: a fase em andamento, os clientes, o caixa, o objetivo e o progresso salvo.

Também liga as janelas de código à AgentDSL: cada janela vira um modelo (``modelo todos``, ``modelo robo1``...)
ou o agente ``gerente``, tudo num programa só, compilado pelo ServicoAgentes (modo com intenções).
"""
import json
import random
from collections import deque
from pathlib import Path

from engine2d import Componente
from engine2d.projeto import acao_dsl
from Cardapio import atomo, confere, descrever_pedido, texto, valor_base
from Cliente import PORTA
from Fases import FASES, PRECOS_ROBO

SALVAR = Path("Saves/progresso.json")
PREFAB_ROBO = "Assets/Prefabs/robo.prefab"
PREFAB_CLIENTE = "Assets/Prefabs/cliente.prefab"
FILA_X, FILA_Y, FILA_PASSO = 385.0, 600.0, 64.0
MAX_ROBOS = 6


class Flutuante(Componente):
    """Texto que sobe e some (dinheiro, falhas)."""
    texto = ""
    cor = (255, 230, 120)
    vida = 1.4

    def atualizar(self, dt):
        self.vida -= dt
        self.transform.y += 30 * dt
        if self.vida <= 0:
            self.gameobject.destruir()

    def desenhar_ui(self, ui):
        x, y = ui.mundo_para_tela(self.transform.x, self.transform.y)
        ui.texto(x, y, self.texto, 15, ancora="center", negrito=True, cor=self.cor,
                 alfa=int(255 * min(1.0, self.vida / 0.5)))


class Loja(Componente):
    def iniciar(self):
        self.cena.servicos["loja"] = self
        self.log = deque(maxlen=80)
        self.progresso = self._ler_progresso()
        self.i = 0
        self.fase = FASES[0]
        self.estado = "menu"           # menu -> pronta -> jogando -> vitoria | esgotado
        self.clientes = []
        self.aplicado = {}             # textos que estão rodando (por janela)
        self._zerar()

    def _zerar(self):
        self.tempo = 0.0
        self.vendas = self.erros = self.desistencias = self.falhas = 0
        self.repetidas = self.jogados = self.mudancas = 0
        self.numero = 0
        self.dinheiro = 0
        self.estrelas = 0
        self.proximo_cliente = 1.0
        self.aviso = ("", 0.0)

    # --- serviços -------------------------------------------------------------------------------------
    @property
    def srv(self):
        return self.cena.servicos.get("agentes")

    def estacao(self, nome):
        est = self.cena.servicos.get("estacoes", {}).get(nome)
        return est if est is not None and est.gameobject.ativo else None

    def robos(self):
        return [g.obter("Robo") for g in self.cena.com_tag("robo") if g.obter("Robo") is not None]

    def registrar(self, linha, tipo="info"):
        self.log.append((linha, tipo))

    def _log_dsl(self, linha, tipo):
        # o raciocínio de rotina (+!objetivo -> plano) é muito; mostra falhas tratadas, erros e imprimir
        if tipo == "evento" and "-!" not in linha:
            return
        if tipo == "mensagem":           # contar / pedir entre os robôs
            self.registrar(linha, "mensagem")
            return
        self.registrar(linha, "falha" if tipo == "evento" else tipo)

    # --- progresso ------------------------------------------------------------------------------------
    def _ler_progresso(self):
        try:
            p = json.loads(SALVAR.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            p = {}
        p.setdefault("liberada", 0)
        p.setdefault("estrelas", {})
        p.setdefault("codigos", {})
        return p

    def salvar(self):
        try:
            SALVAR.parent.mkdir(parents=True, exist_ok=True)
            SALVAR.write_text(json.dumps(self.progresso, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass

    def codigos_salvos(self, i):
        return self.progresso["codigos"].get(str(i), {})

    def guardar_codigos(self, textos):
        self.progresso["codigos"][str(self.i)] = dict(textos)
        self.salvar()

    # --- fases ----------------------------------------------------------------------------------------
    def carregar_fase(self, i):
        self.i = max(0, min(i, len(FASES) - 1))
        self.fase = FASES[self.i]
        self._zerar()
        self.aplicado = {}
        self.estado = "pronta"
        self.log.clear()
        for cli in self.clientes:
            cli.gameobject.destruir()
        self.clientes = []
        for r in self.robos():
            r.gameobject.destruir()
        self.cena.processar_destruicoes(0.0)
        for nome, est in self.cena.servicos.get("estacoes", {}).items():
            est.gameobject.ativo = nome in self.fase["estacoes"]
            est.reiniciar()
            est.encher(self.fase["calda_doses"])
        if self.srv is not None:
            self.srv.ao_registrar = self._log_dsl
        for k in range(self.fase["robos"]):
            self.criar_robo(f"robo{k + 1}")
        self.cena.iniciar_pendentes()
        self.registrar(f"Fase {self.i + 1}: {self.fase['titulo']}", "info")

    def criar_robo(self, nome):
        k = int(nome[4:])
        go = self.cena.instanciar(PREFAB_ROBO, 230 + 70 * (k - 1), 320)
        go.nome = nome
        comp = go.obter("ComportamentoAgente")
        comp.manter_nome = True
        comp.modelo = self._modelo_de(nome, self.srv.sis.modelos if self.srv and self.srv.sis else {})
        return go

    @staticmethod
    def _modelo_de(nome, modelos):
        if nome in modelos:
            return nome
        if "todos" in modelos or not modelos:
            return "todos"
        return next(iter(modelos))

    # --- programa das janelas -------------------------------------------------------------------------
    def montar_fonte(self, textos):
        """Junta as janelas num programa. Devolve (fonte, [(alvo, primeira_linha_da_janela)])."""
        linhas, mapa = [], []
        for alvo, txt in textos.items():
            linhas.append("agente gerente {" if alvo == "gerente" else f"modelo {alvo} {{")
            mapa.append((alvo, len(linhas) + 1))
            linhas += txt.split("\n")
            linhas.append("}")
        return "\n".join(linhas), mapa

    @staticmethod
    def _local(mapa, linha):
        alvo, ini = mapa[0]
        for a, i in mapa:
            if linha >= i:
                alvo, ini = a, i
        return alvo, linha - ini + 1

    def aplicar_programa(self, textos):
        """Compila as janelas e liga os robôs. Devolve (ok, {alvo: [(linha, mensagem, gravidade)]})."""
        fonte, mapa = self.montar_fonte(textos)
        diags_por = {alvo: [] for alvo in textos}
        novos = set(textos) - {"gerente"}
        for r in self.robos():                    # cada robô segue a janela dele (ou a de todos)
            r.comp.modelo = self._modelo_de(r.gameobject.nome, novos)
        ok, diags = self.srv.recompilar(fonte)
        for d in diags:
            if d.pos is not None:
                alvo, lin = self._local(mapa, d.pos.linha)
                diags_por[alvo].append((lin, amigavel(d.mensagem), d.gravidade))
        if not ok:
            return False, diags_por
        self.aplicado = dict(textos)
        maquina = self.estacao("maquina")
        if maquina is not None:
            maquina.usos, maquina.entupida = 0, False
        caldas = self.estacao("caldas")
        if caldas is not None:
            caldas.encher(self.fase["calda_doses"])
        for b in ("bancada1", "bancada2", "bancada3"):
            if self.estacao(b) is not None:
                self.estacao(b).item = None
        for r in self.robos():
            r.reiniciar()
            self.ligar(r)
        ger = self.srv.sis.agentes.get("gerente")
        if ger is not None:
            obj = self._primeiro_objetivo(ger.decl)
            if obj:
                ger.objetivo(obj)
        if self.estado == "pronta":
            self.estado = "jogando"
        self.guardar_codigos(textos)
        return True, diags_por

    def _primeiro_objetivo(self, decl):
        """O objetivo principal da janela: o primeiro +!g (sem argumentos) que nenhum OUTRO plano chama
        com !g nem algum agente pede com pedir(_, g). Assim um robô que só reage (+pronto <- ... !finalizar)
        ou só atende pedidos (+!limpar_maquina) não começa sozinho."""
        from agentdsl import ast as A
        chamados = set()
        programa = self.srv.sis.programa.agentes if self.srv and self.srv.sis else [decl]
        for ag in programa:
            for p in ag.planos:
                for a in p.acoes:
                    if isinstance(a, A.AcaoComunicacao) and a.ato == "pedir":
                        chamados.add(a.literal.nome)
                    elif isinstance(a, A.AcaoObjetivo) and not (ag is decl and p.evento.objetivo
                                                                 and p.evento.literal.nome == a.literal.nome):
                        if ag is decl:
                            chamados.add(a.literal.nome)
        for p in decl.planos:
            if p.evento.tipo == "+!" and not p.evento.literal.args and p.evento.literal.nome not in chamados:
                return p.evento.literal.nome
        return None

    def ligar(self, robo):
        ag = getattr(robo.comp, "ag", None)
        if ag is None:
            robo.ligar_depois = True
            return
        obj = self._primeiro_objetivo(ag.decl)
        if obj:
            ag.objetivo(obj)

    def parar(self):
        for r in self.robos():
            r.reiniciar()
            ag = getattr(r.comp, "ag", None)
            if ag is not None:
                ag.parar_intencoes()
        if self.srv is not None and self.srv.sis is not None:
            ger = self.srv.sis.agentes.get("gerente")
            if ger is not None:
                ger.parar_intencoes()
        self.aplicado = {}

    # --- clientes -------------------------------------------------------------------------------------
    def _novo_cliente(self):
        f = self.fase

        def escolher(opcoes, chance):
            return random.choice(opcoes) if opcoes and random.random() < chance else None
        pedido = {"sabor": random.choice(f["sabores"]), "calda": escolher(f["caldas"], f["chance_calda"]),
                  "cobertura": escolher(f["coberturas"], f["chance_cobertura"])}
        go = self.cena.instanciar(PREFAB_CLIENTE, *PORTA)
        cli = go.obter("Cliente")
        self.numero += 1
        cli.numero = self.numero
        pac = f["paciencia"]
        pac = random.uniform(*pac) if isinstance(pac, (tuple, list)) else pac   # (mín, máx): uns têm pressa
        cli.pedido, cli.paciencia, cli.total = pedido, pac, pac
        self.clientes.append(cli)

    def cliente_numero(self, n):
        return next((c for c in self.clientes if c.numero == n and c.na_loja), None)

    def perguntar(self, robo, cli):
        """O robô perguntou o pedido. Perguntar DE NOVO irrita o cliente: ele paga menos e perde paciência."""
        cli.perguntas.append(robo.nome)
        if len(cli.perguntas) == 1 and random.random() < self.fase["muda_ideia"]:
            cli.mudar_em = random.uniform(1.5, 5.0)       # vai mudar de ideia daqui a pouco
        if len(cli.perguntas) > 1:
            self.repetidas += 1
            cli.paciencia -= 12
            self.flutuar(cli.transform.x, cli.transform.y + 70, "já falei!", (255, 170, 90))
            self.registrar(f"{robo.nome} perguntou de novo ao cliente #{cli.numero} (já tinha falado para "
                           f"{cli.perguntas[0]}): vai pagar menos", "erro")

    def entregar(self, robo, item, cli):
        """O robô entregou ``item`` ao cliente. Devolve True se era o pedido certo."""
        self.clientes.remove(cli)
        x, y = cli.transform.x, cli.transform.y
        if confere(item, cli.pedido):
            valor = valor_base(cli.pedido) + int(3 * max(0.0, cli.paciencia) / cli.total)
            repetidas = len(cli.perguntas) - 1
            if repetidas > 0:
                valor = max(1, valor >> repetidas)      # metade a cada pergunta repetida
            self.dinheiro += valor
            self.vendas += 1
            cli.sair("feliz")
            self.flutuar(x, y + 50, f"+${valor}", (140, 240, 140))
            self.registrar(f"{robo.gameobject.nome} vendeu {descrever_pedido(cli.pedido)} (+${valor})", "venda")
            return True
        self.erros += 1
        cli.sair("bravo")
        self.flutuar(x, y + 50, "pedido errado!", (255, 110, 100))
        self.registrar(f"{robo.gameobject.nome} entregou o pedido errado (pediram {descrever_pedido(cli.pedido)})",
                       "erro")
        return False

    # --- avisos dos robôs -----------------------------------------------------------------------------
    def falhou(self, robo, motivo):
        self.falhas += 1
        self.registrar(f"{robo.gameobject.nome}: falhou ({motivo})", "falha")

    def entupiu(self):
        if self.fase["entupir_zera"] and self.estado == "jogando":
            if self.vendas:
                self.aviso = (f"A máquina entupiu! As {self.vendas} vendas voltaram a zero.", 4.0)
            self.vendas = 0
            self.registrar("a máquina entupiu: as vendas da fase voltaram a zero", "erro")

    def efeito(self, robo, txt, cor=(255, 120, 100)):
        self.flutuar(robo.transform.x, robo.transform.y + 40, txt, cor)

    def flutuar(self, x, y, txt, cor):
        go = self.cena.criar("texto", x, y, componentes=[Flutuante()])
        f = go.obter(Flutuante)
        f.texto, f.cor = txt, cor

    # --- gerente -------------------------------------------------------------------------------------
    def preco_robo(self):
        n = len(self.robos())
        return PRECOS_ROBO[min(n - 1, len(PRECOS_ROBO) - 1)]

    def comprar_robo(self):
        n = len(self.robos())
        if n >= MAX_ROBOS or self.dinheiro < self.preco_robo():
            return False
        self.dinheiro -= self.preco_robo()
        go = self.criar_robo(f"robo{n + 1}")
        go.obter("Robo").ligar_depois = True          # começa pelo objetivo principal assim que nascer
        self.registrar(f"o gerente comprou o {go.nome}", "venda")
        self.flutuar(go.transform.x, go.transform.y + 40, "robô novo!", (150, 220, 255))
        return True

    def _percepcoes_gerente(self):
        if self.srv is None or self.srv.sis is None:
            return
        ger = self.srv.sis.agentes.get("gerente")
        if ger is None or ger.corpo is None:
            return
        ger.corpo.perceber({("dinheiro", (self.dinheiro,)), ("preco", (atomo("robo"), self.preco_robo())),
                            ("robos", (len(self.robos()),))})

    # --- quadro --------------------------------------------------------------------------------------
    def atualizar(self, dt):
        self.aviso = (self.aviso[0], max(0.0, self.aviso[1] - dt))
        for r in self.robos():
            if getattr(r, "ligar_depois", False) and getattr(r.comp, "ag", None) is not None:
                r.ligar_depois = False
                self.ligar(r)
        if self.estado != "jogando":
            return
        f = self.fase
        self.tempo += dt
        self.proximo_cliente -= dt
        if self.proximo_cliente <= 0:
            if len(self.clientes) < f["max_fila"]:
                self._novo_cliente()
            fator = len(self.robos()) if "robos" in f["objetivo"] else 1
            self.proximo_cliente = random.uniform(*f["chegada"]) / max(1, fator)
        for cli in self.clientes:
            if cli.mudar_em is not None and cli.estado == "esperando":
                cli.mudar_em -= dt
                if cli.mudar_em <= 0:
                    cli.mudar_em = None
                    self._mudar_ideia(cli)
        for k, cli in enumerate(list(self.clientes)):
            if cli.estado == "esperando" and cli.paciencia <= 0:
                self.clientes.remove(cli)
                cli.sair("bravo")
                self.desistencias += 1
                self.registrar(f"um cliente cansou de esperar ({descrever_pedido(cli.pedido)})", "erro")
        for k, cli in enumerate(self.clientes):
            cli.ir_para(FILA_X - FILA_PASSO * k, FILA_Y)
        self._percepcoes_gerente()
        self._conferir_objetivo()

    def _mudar_ideia(self, cli):
        """O cliente troca o sabor. Só quem perguntou percebe (anotou / pedido_sabor mudam sozinhos)."""
        outros = [s for s in self.fase["sabores"] if s != cli.pedido["sabor"]]
        if not outros:
            return
        cli.pedido = dict(cli.pedido, sabor=random.choice(outros))
        cli.mudou = 1.6
        self.mudancas += 1
        self.flutuar(cli.transform.x, cli.transform.y + 70, f"mudei: {cli.pedido['sabor']}!", (150, 200, 255))
        self.registrar(f"o cliente #{cli.numero} mudou de ideia: agora quer {cli.pedido['sabor']}", "info")

    def _conferir_objetivo(self):
        o = self.fase["objetivo"]
        if "robos" in o:
            venceu = len(self.robos()) >= o["robos"] and self.dinheiro >= o["dinheiro"]
        elif "dinheiro" in o:
            venceu = self.dinheiro >= o["dinheiro"]
        else:
            venceu = self.vendas >= o["vendas"]
        if venceu:
            t3, t2 = self.fase["estrelas"]
            self.estrelas = 3 if self.tempo <= t3 else (2 if self.tempo <= t2 else 1)
            self.estado = "vitoria"
            chave = str(self.i)
            self.progresso["estrelas"][chave] = max(self.estrelas, self.progresso["estrelas"].get(chave, 0))
            self.progresso["liberada"] = max(self.progresso["liberada"], min(self.i + 1, len(FASES) - 1))
            if self.i == len(FASES) - 1:
                self.progresso["zerou"] = True
            self.salvar()
            self.registrar(f"Fase concluída em {int(self.tempo)} s!", "venda")
        elif o.get("tempo") and self.tempo >= o["tempo"]:
            self.estado = "esgotado"
            self.registrar("o tempo acabou", "erro")

    def resumo_objetivo(self):
        """(texto, fração) do objetivo para a barra do alto."""
        o = self.fase["objetivo"]
        if "robos" in o:
            n = len(self.robos())
            fr = (min(1.0, n / o["robos"]) + min(1.0, max(0, self.dinheiro) / o["dinheiro"])) / 2
            return f"robôs {n}/{o['robos']}   caixa ${self.dinheiro}/{o['dinheiro']}", fr
        if "dinheiro" in o:
            return f"caixa ${self.dinheiro}/{o['dinheiro']}", min(1.0, max(0, self.dinheiro) / o["dinheiro"])
        return f"vendas certas {self.vendas}/{o['vendas']}", self.vendas / o["vendas"]


@acao_dsl("comprar", "atomo", descricao="gerente: compra uma melhoria (robo)")
def acao_comprar(corpo, agente, coisa):
    loja = corpo.cena.servicos["loja"] if corpo is not None else None
    if loja is None or texto(coisa) != "robo":
        return False
    return None if loja.comprar_robo() else False


TROCAS = (("esperava ';' ou '.'", "faltou ';' entre os comandos ou '.' no fim"),
          ("ação desconhecida", "comando desconhecido"),
          ("no fim do plano", "no fim do plano (todo plano termina com '.')"))


def amigavel(msg: str) -> str:
    for de, para in TROCAS:
        msg = msg.replace(de, para)
    return msg
