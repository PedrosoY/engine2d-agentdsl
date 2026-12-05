"""Análise semântica: tabela de símbolos, escopo de variáveis e verificação de tipos.

Escopos (aninhados):
    global  → nomes dos agentes
    agente  → assinaturas das crenças (nome/aridade → tipos dos argumentos)
    plano   → variáveis (ligadas no evento ou no contexto)

Tipos: num, atomo, texto, ? (desconhecido, ex.: variável cujo tipo não se infere).
Tipos especiais de parâmetro de ação (são átomos com verificação extra):
    modelo → precisa ser um `modelo` declarado no programa (ex.: invocar(zumbi, 3));
    crenca → nome de crença que a ação vai adicionar (ex.: temporizador(1.5, pronto)).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import ast as A
from .erros import Diagnostico, Posicao

NUM, ATOMO, TEXTO, DESCONHECIDO = "num", "atomo", "texto", "?"
MODELO, CRENCA = "modelo", "crenca"


@dataclass(frozen=True)
class Assinatura:
    """Assinatura de uma ação: tipos dos parâmetros. ``variadica`` aceita N argumentos."""
    tipos: tuple = ()
    descricao: str = ""
    variadica: bool = False


# Ações que todo agente ligado a um GameObject sabe executar (ver componente.py).
ACOES_ENGINE: dict[str, Assinatura] = {
    "mover": Assinatura((NUM, NUM), "desloca o sprite (dx, dy) uma vez"),
    "posicionar": Assinatura((NUM, NUM), "coloca o sprite em (x, y)"),
    "rotacionar": Assinatura((NUM,), "gira o sprite N graus uma vez"),
    "girar": Assinatura((NUM,), "rotação contínua (graus por segundo)"),
    "escalar": Assinatura((NUM,), "multiplica a escala pelo fator"),
    "velocidade": Assinatura((NUM, NUM), "movimento contínuo (px/s em x e y)"),
    "inverter": Assinatura((), "inverte a velocidade atual"),
    "parar": Assinatura((), "zera velocidade e rotação contínua"),
    "perseguir": Assinatura((ATOMO, NUM), "anda em direção ao agente/objeto alvo"),
    "fugir": Assinatura((ATOMO, NUM), "anda para longe do alvo"),
    "mudar_camada": Assinatura((NUM,), "muda a camada de renderização"),
    "cor": Assinatura((NUM, NUM, NUM), "tinta RGB (0 a 1)"),
    "sumir": Assinatura((), "esconde o sprite"),
    "aparecer": Assinatura((), "mostra o sprite"),
    "imprimir": Assinatura((), "escreve no log", variadica=True),
    "trocar_imagem": Assinatura((TEXTO,), "troca a imagem do sprite"),
    "temporizador": Assinatura((NUM, CRENCA), "após N segundos adiciona a crença"),
    "invocar": Assinatura((MODELO, NUM), "cria N instâncias do modelo (onde o jogo decidir)"),
    "invocar_aqui": Assinatura((MODELO, NUM), "cria N instâncias do modelo na posição do agente"),
    "invocar_serie": Assinatura((MODELO, NUM, NUM), "cria N instâncias, uma a cada T segundos"),
    "morrer": Assinatura((), "destrói o GameObject do agente"),
    "piscar": Assinatura((), "pisca o sprite (feedback de dano)"),
}


@dataclass
class SimboloAgente:
    nome: str
    pos: Posicao | None
    crencas: dict = field(default_factory=dict)   # (nome, aridade) -> [tipos]
    objetivos: set = field(default_factory=set)   # (nome, aridade) com plano +!nome


class TabelaSimbolos:
    def __init__(self):
        self.agentes: dict[str, SimboloAgente] = {}
        self.pilha: list[dict] = []   # escopos de variáveis (plano)

    def abrir_escopo(self):
        self.pilha.append({})

    def fechar_escopo(self):
        return self.pilha.pop()

    def declarar_var(self, nome: str, tipo: str, pos):
        esc = self.pilha[-1]
        if nome in esc:
            info = esc[nome]
            info["usos"] += 1
            if info["tipo"] == DESCONHECIDO:
                info["tipo"] = tipo
        else:
            esc[nome] = {"tipo": tipo, "pos": pos, "usos": 1}

    def buscar_var(self, nome: str):
        for esc in reversed(self.pilha):
            if nome in esc:
                return esc[nome]
        return None

    def descrever(self) -> str:
        linhas = ["Tabela de símbolos"]
        for ag in self.agentes.values():
            linhas.append(f"  agente {ag.nome} ({ag.pos})")
            for (n, ar), tipos in sorted(ag.crencas.items()):
                linhas.append(f"    crença {n}/{ar}: ({', '.join(tipos)})")
        return "\n".join(linhas)


class AnalisadorSemantico:
    def __init__(self, acoes: dict[str, Assinatura] | None = None,
                 percepcoes: dict[tuple, tuple] | None = None, alvos=()):
        """``percepcoes``: crenças que o AMBIENTE adiciona/remove, (nome, aridade) → tipos.
        Servem para não avisar "evento nunca acontece" e para inferir tipos.
        ``alvos``: nomes de objetos do ambiente que não são agentes (ex.: jogador)."""
        self.acoes = dict(ACOES_ENGINE if acoes is None else acoes)
        self.percepcoes = dict(percepcoes or {})
        self.alvos_extras = set(alvos)
        self.tabela = TabelaSimbolos()
        self.diags: list[Diagnostico] = []

    # --- diagnósticos -----------------------------------------------------
    def _erro(self, msg, pos):
        self.diags.append(Diagnostico("semantico", msg, pos))

    def _aviso(self, msg, pos):
        self.diags.append(Diagnostico("semantico", msg, pos, gravidade="aviso"))

    # --- herança -----------------------------------------------------------
    def _resolver_heranca(self, prog: A.Programa) -> None:
        """Copia crenças e planos do pai para o filho (planos do filho têm prioridade).

        Regras: o pai precisa existir e estar declarado ANTES do filho (o que também
        impede ciclos). Uma crença inicial do filho com mesmo nome/aridade substitui a do pai.
        """
        vistos: dict[str, A.Agente] = {}
        for ag in prog.agentes:
            if ag.pai is not None:
                pai = vistos.get(ag.pai)
                if pai is None:
                    existe = any(a.nome == ag.pai for a in prog.agentes)
                    self._erro(f"agente pai '{ag.pai}' " + ("deve ser declarado antes de " if existe
                               else "não existe (herança em ") + f"'{ag.nome}'" + ("" if existe else ")"),
                               ag.pai_pos)
                else:
                    proprias = {(c.nome, c.aridade) for c in ag.crencas}
                    ag.crencas = [c for c in pai.crencas if (c.nome, c.aridade) not in proprias] + ag.crencas
                    ag.planos = ag.planos + list(pai.planos)
                    ag.regras = ag.regras + list(pai.regras)
                    if ag.sprite is None:
                        ag.sprite = pai.sprite
            vistos.setdefault(ag.nome, ag)

    # --- entrada ----------------------------------------------------------
    def analisar(self, prog: A.Programa) -> list[Diagnostico]:
        self._resolver_heranca(prog)
        diags_heranca = len(self.diags)
        nomes_alvo = set()
        for ag in prog.agentes:
            if ag.nome in self.tabela.agentes:
                ant = self.tabela.agentes[ag.nome].pos
                self._erro(f"agente '{ag.nome}' já foi definido (linha {ant.linha})", ag.pos)
                continue
            self.tabela.agentes[ag.nome] = SimboloAgente(ag.nome, ag.pos)
            nomes_alvo.add(ag.nome)
        self.nomes_agentes = nomes_alvo
        self.nomes_modelos = {ag.nome for ag in prog.agentes if getattr(ag, "eh_modelo", False)}
        # Comunicação: o que um agente CONTA vira crença de outro (pode ser qualquer um, o destino
        # pode ser uma variável), então conta como "produzida" para todos; e todo pedir(_, g) precisa
        # de algum agente com um plano +!g.
        self.contadas = set()
        self.objetivos_globais = set()
        for ag in prog.agentes:
            for p in ag.planos:
                if p.evento.objetivo and p.evento.op == "+":
                    self.objetivos_globais.add((p.evento.literal.nome, p.evento.literal.aridade))
                for a in p.acoes:
                    # a resposta de um consultar chega como se o outro tivesse contado
                    if isinstance(a, A.AcaoComunicacao) and a.ato in ("contar", "consultar"):
                        self.contadas.add((a.literal.nome, a.literal.aridade))
        for ag in prog.agentes:
            if self.tabela.agentes.get(ag.nome) and self.tabela.agentes[ag.nome].pos is ag.pos:
                self._agente(ag, self.tabela.agentes[ag.nome])
        # Planos herdados são analisados em cada filho: remove diagnósticos repetidos.
        unicos, vistos = self.diags[:diags_heranca], set()
        for d in self.diags[diags_heranca:]:
            chave = (d.mensagem, d.pos, d.gravidade)
            if chave not in vistos:
                vistos.add(chave)
                unicos.append(d)
        self.diags = sorted(unicos, key=lambda d: (d.pos.linha, d.pos.coluna) if d.pos else (0, 0))
        return self.diags

    def _agente(self, ag: A.Agente, sim: SimboloAgente):
        # 1) crenças iniciais: devem ser fatos ("ground"), sem variáveis
        for c in ag.crencas:
            tipos = []
            for arg in c.args:
                if self._tem_variavel(arg):
                    self._erro(f"crença inicial '{c}' não pode conter variáveis", arg.pos or c.pos)
                    tipos.append(DESCONHECIDO)
                else:
                    tipos.append(self._tipo_expr(arg, contexto_tipos=False))
            self._registrar_crenca(sim, c, tipos)
        for chave, tipos in self.percepcoes.items():
            sim.crencas.setdefault(chave, list(tipos))
        # 2) crenças produzidas pelos próprios planos (+lit / -+lit)
        produzidas = {(c.nome, c.aridade) for c in ag.crencas} | set(self.percepcoes) | self.contadas
        for p in ag.planos:
            for a in p.acoes:
                if isinstance(a, A.AcaoCrenca) and a.op in ("+", "-+"):
                    produzidas.add((a.literal.nome, a.literal.aridade))
                elif isinstance(a, A.AcaoExterna) and a.nome in self.acoes:
                    # ex.: temporizador(1.5, pronto) adiciona a crença "pronto" mais tarde
                    for arg, tipo in zip(a.args, self.acoes[a.nome].tipos):
                        if tipo == CRENCA and isinstance(arg, A.Atomo):
                            produzidas.add((arg.nome, 0))
        # objetivos: cada plano +!g declara o objetivo g
        sim.objetivos = {(p.evento.literal.nome, p.evento.literal.aridade) for p in ag.planos
                         if p.evento.objetivo and p.evento.op == "+"}
        # regras: crenças deduzidas (não geram eventos)
        self.deduzidas = {(r.cabeca.nome, r.cabeca.aridade) for r in ag.regras}
        for r in ag.regras:
            self._regra(r, sim)
        # 3) planos
        for p in ag.planos:
            self._plano(p, sim, produzidas)

    def _registrar_crenca(self, sim, lit: A.Literal, tipos):
        chave = (lit.nome, lit.aridade)
        mesmas = [k for k in sim.crencas if k[0] == lit.nome and k[1] != lit.aridade]
        if mesmas:
            self._aviso(f"crença '{lit.nome}' usada com aridades diferentes "
                        f"({lit.aridade} e {mesmas[0][1]})", lit.pos)
        if chave not in sim.crencas:
            sim.crencas[chave] = list(tipos)
        else:
            antigo = sim.crencas[chave]
            for i, (t_old, t_new) in enumerate(zip(antigo, tipos)):
                if t_old == DESCONHECIDO:
                    antigo[i] = t_new
                elif t_new not in (DESCONHECIDO, t_old):
                    self._erro(f"argumento {i + 1} de '{lit.nome}' é {t_old} em outro lugar, mas aqui é {t_new}",
                               lit.pos)

    # --- planos -----------------------------------------------------------
    def _plano(self, p: A.Plano, sim: SimboloAgente, produzidas: set):
        t = self.tabela
        t.abrir_escopo()
        if not hasattr(self, "deduzidas"):
            self.deduzidas = set()
        ev = p.evento.literal
        if p.evento.objetivo:
            if p.evento.op == "-" and (ev.nome, ev.aridade) not in sim.objetivos:
                self._aviso(f"'-!{ev.nome}' trata a falha de um objetivo que não tem plano '+!{ev.nome}'",
                            p.evento.pos)
        elif (ev.nome, ev.aridade) in self.deduzidas and (ev.nome, ev.aridade) not in produzidas:
            self._aviso(f"o evento '{p.evento}' nunca será gerado: '{ev.nome}' é deduzida por uma regra (:-) e "
                        f"regras não geram eventos; use-a no contexto do plano", p.evento.pos)
        elif (ev.nome, ev.aridade) not in produzidas:
            self._aviso(f"o evento '{p.evento}' nunca será gerado: a crença '{ev.nome}/{ev.aridade}' "
                        f"não é inicial, não é percepção do ambiente e nenhum plano a adiciona", p.evento.pos)
        # O evento liga as variáveis que aparecem nele.
        self._ligar_literal(ev, sim)
        if isinstance(p.evento.fonte, A.Variavel):
            t.declarar_var(p.evento.fonte.nome, ATOMO, p.evento.fonte.pos)
        if p.evento.fonte is not None and p.evento.objetivo:
            self._erro("[fonte(...)] só vale para crenças, não para objetivos", p.evento.pos)

        self._condicoes(p.contexto, sim)
        self._condicoes(p.manutencao, sim)

        for a in p.acoes:
            if isinstance(a, A.AcaoObjetivo):
                self._usar_vars(a.literal, f"em '!{a.literal.nome}'")
                if (a.literal.nome, a.literal.aridade) not in sim.objetivos:
                    sug = self._parecida(a.literal.nome, {n for n, _ in sim.objetivos})
                    self._erro(f"o objetivo '!{a.literal.nome}' não tem nenhum plano '+!{a.literal.nome}'"
                               + (f" (quis dizer '!{sug}'?)" if sug else ""), a.pos)
            elif isinstance(a, A.AcaoDesistir):
                self._usar_vars(a.literal, "em 'desistir'", livres=True)
                if (a.literal.nome, a.literal.aridade) not in sim.objetivos:
                    sug = self._parecida(a.literal.nome, {n for n, _ in sim.objetivos})
                    self._erro(f"'desistir({a.literal})': o agente não tem o objetivo '+!{a.literal.nome}'"
                               + (f" (quis dizer '{sug}'?)" if sug else ""), a.pos)
            elif isinstance(a, A.AcaoComunicacao):
                self._comunicacao(a)
            elif isinstance(a, A.AcaoCrenca):
                self._usar_vars(a.literal, f"em '{a.op}{a.literal.nome}'")
                tipos = [self._tipo_expr(x) for x in a.literal.args]
                self._registrar_crenca(sim, a.literal, tipos)
            else:
                self._acao(a)

        self._fechar_escopo_plano()

    def _fechar_escopo_plano(self):
        escopo = self.tabela.fechar_escopo()
        for nome, info in escopo.items():
            if info["usos"] == 1 and not nome.startswith("_"):
                self._aviso(f"variável '{nome}' aparece uma só vez no plano (use _{nome} se for proposital)",
                            info["pos"])

    def _regra(self, r: A.Regra, sim):
        """cabeca :- corpo. As condições ligam as variáveis; a cabeça só pode usar variáveis ligadas."""
        self.tabela.abrir_escopo()
        self._condicoes(r.corpo, sim)
        for v in self._variaveis(r.cabeca):
            info = self.tabela.buscar_var(v.nome)
            if info is None:
                self._erro(f"variável '{v.nome}' na cabeça da regra '{r.cabeca}' não aparece nas condições "
                           f"depois de ':-'", v.pos)
            else:
                info["usos"] += 1
        tipos = [self._tipo_expr(x) for x in r.cabeca.args]
        self._registrar_crenca(sim, r.cabeca, tipos)
        self._fechar_escopo_plano()

    def _condicoes(self, conds, sim):
        for cond in conds:
            if isinstance(cond, A.CondLiteral):
                if cond.negado:
                    # Negação por falha: só é segura com variáveis já ligadas. A exceção são as
                    # anônimas (_X): "nao carregando(_X)" = não há nenhuma crença carregando(...).
                    self._usar_vars(cond.literal, "na negação 'nao'", anonimas_livres=True)
                    self._checar_tipos_literal(cond.literal, sim)
                else:
                    self._ligar_literal(cond.literal, sim)
                f = cond.fonte
                if isinstance(f, A.Variavel):
                    if cond.negado:
                        self._usar_vars(f, "em [fonte(...)]", anonimas_livres=True)
                    else:
                        self.tabela.declarar_var(f.nome, ATOMO, f.pos)
                elif isinstance(f, A.Atomo) and f.nome not in ("eu", "percepcao") \
                        and f.nome not in self.nomes_agentes and f.nome not in self.alvos_extras:
                    self._aviso(f"fonte '{f.nome}' não é eu, percepcao nem um agente declarado", f.pos)
            elif isinstance(cond, A.Comparacao):
                self._usar_vars(cond.esq, "na comparação")
                self._usar_vars(cond.dir, "na comparação")
                te, td = self._tipo_expr(cond.esq), self._tipo_expr(cond.dir)
                if cond.op not in ("==", "!="):
                    for lado, tp in ((cond.esq, te), (cond.dir, td)):
                        if tp not in (NUM, DESCONHECIDO):
                            self._erro(f"o operador '{cond.op}' exige números, mas '{lado}' é {tp}", cond.pos)
                elif DESCONHECIDO not in (te, td) and te != td:
                    self._aviso(f"comparação '{cond}' entre tipos diferentes ({te} e {td}) é sempre "
                                f"{'falsa' if cond.op == '==' else 'verdadeira'}", cond.pos)

    def _ligar_literal(self, lit: A.Literal, sim):
        tipos_crenca = sim.crencas.get((lit.nome, lit.aridade))
        for i, arg in enumerate(lit.args):
            if isinstance(arg, A.Variavel):
                tipo = tipos_crenca[i] if tipos_crenca and i < len(tipos_crenca) else DESCONHECIDO
                self.tabela.declarar_var(arg.nome, tipo, arg.pos)
            else:
                self._usar_vars(arg, f"em '{lit.nome}'")
                self._tipo_expr(arg)
        self._checar_tipos_literal(lit, sim)

    def _checar_tipos_literal(self, lit, sim):
        tipos_crenca = sim.crencas.get((lit.nome, lit.aridade))
        if not tipos_crenca:
            return
        for i, arg in enumerate(lit.args):
            if isinstance(arg, A.Variavel):
                continue
            tp = self._tipo_expr(arg)
            esperado = tipos_crenca[i]
            if DESCONHECIDO not in (tp, esperado) and tp != esperado:
                self._erro(f"argumento {i + 1} de '{lit.nome}' deveria ser {esperado}, mas '{arg}' é {tp}", lit.pos)

    def _comunicacao(self, a: A.AcaoComunicacao):
        d, lit = a.destino, a.literal
        if isinstance(d, A.Variavel):
            self._usar_vars(d, f"em '{a.ato}'")
        elif d.nome != "todos" and d.nome not in self.nomes_agentes and d.nome not in self.alvos_extras:
            sug = self._parecida(d.nome, self.nomes_agentes | self.alvos_extras)
            self._aviso(f"'{d.nome}' em '{a.ato}' não é um agente declarado"
                        + (f" (quis dizer '{sug}'?)" if sug else ""), d.pos)
        # consultar(R, pedido(N, S)): as variáveis sem valor são a PERGUNTA (o outro preenche)
        self._usar_vars(lit, f"em '{a.ato}'", livres=a.ato == "consultar")
        for arg in lit.args:
            self._tipo_expr(arg)
        if a.ato == "pedir" and (lit.nome, lit.aridade) not in self.objetivos_globais:
            sug = self._parecida(lit.nome, {n for n, _ in self.objetivos_globais})
            self._erro(f"nenhum agente tem um plano '+!{lit.nome}' para atender '{a}'"
                       + (f" (quis dizer '{sug}'?)" if sug else ""), lit.pos)

    def _acao(self, a: A.AcaoExterna):
        sig = self.acoes.get(a.nome)
        if sig is None:
            sugestao = self._parecida(a.nome, self.acoes)
            self._erro(f"ação desconhecida '{a.nome}'" + (f" (quis dizer '{sugestao}'?)" if sugestao else ""), a.pos)
            for arg in a.args:
                self._usar_vars(arg, f"em '{a.nome}'")
            return
        for arg in a.args:
            self._usar_vars(arg, f"em '{a.nome}'")
        if not sig.variadica and len(a.args) != len(sig.tipos):
            self._erro(f"'{a.nome}' espera {len(sig.tipos)} argumento(s), recebeu {len(a.args)}", a.pos)
            return
        for i, (arg, esperado) in enumerate(zip(a.args, sig.tipos)):
            tp = self._tipo_expr(arg)
            if esperado in (MODELO, CRENCA):
                if not isinstance(arg, A.Atomo):
                    self._erro(f"argumento {i + 1} de '{a.nome}' deve ser um nome de "
                               f"{'modelo' if esperado == MODELO else 'crença'} escrito diretamente, "
                               f"mas '{arg}' é {tp}", arg.pos or a.pos)
                elif esperado == MODELO and arg.nome not in self.nomes_modelos:
                    if arg.nome in self.nomes_agentes:
                        self._erro(f"'{arg.nome}' é um agente único, não um modelo: declare-o com "
                                   f"'modelo {arg.nome} {{ ... }}' para poder invocá-lo", arg.pos)
                    else:
                        sug = self._parecida(arg.nome, self.nomes_modelos)
                        self._erro(f"modelo '{arg.nome}' não foi declarado"
                                   + (f" (quis dizer '{sug}'?)" if sug else ""), arg.pos)
                continue
            if esperado == ATOMO and isinstance(arg, A.Atomo) and arg.nome not in self.nomes_agentes \
                    and arg.nome not in getattr(self, "alvos_extras", set()):
                self._aviso(f"alvo '{arg.nome}' em '{a.nome}' não é um agente declarado", arg.pos)
            if DESCONHECIDO not in (tp, esperado) and tp != esperado:
                self._erro(f"argumento {i + 1} de '{a.nome}' deveria ser {esperado}, mas '{arg}' é {tp}",
                           arg.pos or a.pos)

    # --- expressões ---------------------------------------------------------
    def _usar_vars(self, no, onde: str, anonimas_livres: bool = False, livres: bool = False):
        """Toda variável usada precisa estar ligada antes (regra de escopo). ``livres``: variáveis sem
        valor são permitidas (casam com qualquer coisa)."""
        for v in self._variaveis(no):
            if (anonimas_livres and v.nome.startswith("_") or livres) and self.tabela.buscar_var(v.nome) is None:
                continue
            info = self.tabela.buscar_var(v.nome)
            if info is None:
                self._erro(f"variável '{v.nome}' usada {onde} sem estar ligada no evento ou no contexto", v.pos)
                self.tabela.declarar_var(v.nome, DESCONHECIDO, v.pos)  # evita erro repetido
                self.tabela.pilha[-1][v.nome]["usos"] = 2
            else:
                info["usos"] += 1

    def _variaveis(self, no):
        if isinstance(no, A.Variavel):
            yield no
        elif isinstance(no, A.BinOp):
            yield from self._variaveis(no.esq)
            yield from self._variaveis(no.dir)
        elif isinstance(no, A.Negativo):
            yield from self._variaveis(no.expr)
        elif isinstance(no, A.Literal):
            for a in no.args:
                yield from self._variaveis(a)

    def _tem_variavel(self, no) -> bool:
        return any(True for _ in self._variaveis(no))

    def _tipo_expr(self, no, contexto_tipos: bool = True) -> str:
        if isinstance(no, A.Numero):
            return NUM
        if isinstance(no, A.Texto):
            return TEXTO
        if isinstance(no, A.Atomo):
            return ATOMO
        if isinstance(no, A.Variavel):
            info = self.tabela.buscar_var(no.nome) if contexto_tipos and self.tabela.pilha else None
            return info["tipo"] if info else DESCONHECIDO
        if isinstance(no, A.Negativo):
            t = self._tipo_expr(no.expr, contexto_tipos)
            if t not in (NUM, DESCONHECIDO):
                self._erro(f"'-' aplicado a um valor do tipo {t} ('{no.expr}')", no.pos)
            return NUM
        if isinstance(no, A.BinOp):
            for lado in (no.esq, no.dir):
                t = self._tipo_expr(lado, contexto_tipos)
                if t not in (NUM, DESCONHECIDO):
                    self._erro(f"operação aritmética '{no.op}' com valor do tipo {t} ('{lado}')", no.pos)
                if isinstance(lado, A.Variavel) and t == DESCONHECIDO and contexto_tipos and self.tabela.pilha:
                    info = self.tabela.buscar_var(lado.nome)
                    if info:
                        info["tipo"] = NUM   # inferência: usada em conta => número
            if no.op in ("/", "%") and isinstance(no.dir, A.Numero) and no.dir.valor == 0:
                self._erro("divisão por zero", no.pos)
            return NUM
        return DESCONHECIDO

    @staticmethod
    def _parecida(nome, opcoes):
        import difflib
        m = difflib.get_close_matches(nome, list(opcoes), n=1, cutoff=0.6)
        return m[0] if m else None
