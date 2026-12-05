"""Interpretador: crenças → eventos → seleção de plano → contexto → ações.

Ciclo de raciocínio (simplificação do ciclo do Jason):
  1. Uma alteração na base de crenças B_t → B_{t+1} gera um evento (+b ou -b).
  2. O evento entra na fila do agente.
  3. Para o evento da frente da fila, buscam-se os planos RELEVANTES
     (mesmo tipo, nome e aridade e cujo gatilho unifica com o evento).
  4. O primeiro plano (ordem do código) cujo CONTEXTO é satisfeito é APLICÁVEL.
  5. As ações do corpo são executadas em ordem. Ações de crença geram novos
     eventos (processados nos próximos passos); ações externas vão para o ambiente.

Modo com INTENÇÕES (``SistemaAgentes(..., intencoes=True)``), como no Jason:
  * cada plano escolhido vira uma intenção: uma pilha de quadros (o plano e o que falta dele);
  * uma ação que leva tempo (o ambiente devolve ``PENDENTE``) pausa a intenção até o corpo
    chamar ``Espera.concluir(ok)``;
  * ``!g`` no meio do plano empilha o plano de g: o que vem depois espera g terminar;
    ``!g`` no fim do plano não empilha (chamada de cauda), então repetir para sempre não cresce;
  * se uma ação ou objetivo falha, a falha sobe pelos objetivos até achar um plano ``-!g``;
    ele roda no lugar de g e, quando termina, a intenção continua depois de ``!g``;
  * o agente cuida de uma intenção por vez, na ordem em que surgiram.
"""
from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass

from . import ast as A
from .erros import Diagnostico, ErroCompilacao, ErroExecucao
from .parser import analisar
from .semantica import AnalisadorSemantico


@dataclass(frozen=True)
class Simbolo:
    """Valor de um átomo em tempo de execução (distinto de um texto)."""
    nome: str

    def __str__(self):
        return self.nome

    __repr__ = __str__


def formatar_valor(v) -> str:
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, str):
        return f'"{v}"'
    return str(v)


def formatar_crenca(c) -> str:
    nome, args = c
    return nome + (f"({', '.join(formatar_valor(a) for a in args)})" if args else "")


# ---------------------------------------------------------------------------
# Avaliação de expressões e unificação
# ---------------------------------------------------------------------------
def avaliar(no, subst: dict):
    if isinstance(no, A.Numero):
        return no.valor
    if isinstance(no, A.Texto):
        return no.valor
    if isinstance(no, A.Atomo):
        return Simbolo(no.nome)
    if isinstance(no, A.Variavel):
        if no.nome not in subst:
            raise ErroExecucao(f"variável '{no.nome}' sem valor")
        return subst[no.nome]
    if isinstance(no, A.Negativo):
        return -avaliar(no.expr, subst)
    if isinstance(no, A.BinOp):
        a, b = avaliar(no.esq, subst), avaliar(no.dir, subst)
        if not all(isinstance(x, (int, float)) for x in (a, b)):
            raise ErroExecucao(f"operação '{no.op}' com valores não numéricos ({a}, {b})")
        if no.op == "+":
            return a + b
        if no.op == "-":
            return a - b
        if no.op == "*":
            return a * b
        if b == 0:
            raise ErroExecucao("divisão por zero")
        if no.op == "%":
            return a % b
        return a / b
    raise ErroExecucao(f"expressão desconhecida {no!r}")


def unificar(padroes: list, valores: tuple, subst: dict) -> dict | None:
    """Unifica argumentos do literal (AST) com valores concretos. Devolve nova substituição ou None."""
    if len(padroes) != len(valores):
        return None
    s = dict(subst)
    for p, v in zip(padroes, valores):
        if isinstance(p, A.Variavel):
            if p.nome.startswith("_") and p.nome == "_":
                continue
            if p.nome in s:
                if s[p.nome] != v:
                    return None
            else:
                s[p.nome] = v
        else:
            if avaliar(p, s) != v:
                return None
    return s


class _Livre:
    """Variável sem valor, mostrada pelo nome no log (ex.: consultar(robo2, idade(I)))."""
    def __init__(self, nome):
        self.nome = nome

    def __str__(self):
        return self.nome

    __repr__ = __str__


def _mostrar(no, s):
    try:
        return avaliar(no, s)
    except ErroExecucao:
        return _Livre(str(no))


_LIVRE = object()      # argumento ainda sem valor (ao casar com a cabeça de uma regra)


def _variaveis(no):
    if isinstance(no, A.Variavel):
        yield no
    elif isinstance(no, (A.BinOp,)):
        yield from _variaveis(no.esq)
        yield from _variaveis(no.dir)
    elif isinstance(no, A.Negativo):
        yield from _variaveis(no.expr)
    elif isinstance(no, A.Literal):
        for a in no.args:
            yield from _variaveis(a)


COMPARADORES = {
    "<": lambda a, b: a < b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b, "==": lambda a, b: a == b, "!=": lambda a, b: a != b,
}


# ---------------------------------------------------------------------------
# Intenções (modo com ações que levam tempo)
# ---------------------------------------------------------------------------
PENDENTE = object()     # o ambiente devolve isto quando a ação ainda vai demorar
MAX_INTENCOES = 40


class Espera:
    """Uma ação em andamento. O corpo chama ``concluir(True)`` quando ela acaba bem ou
    ``concluir(False, motivo)`` quando falha."""

    def __init__(self, agente, intencao):
        self.agente, self.intencao, self.ativa = agente, intencao, True

    def concluir(self, ok: bool = True, motivo: str | None = None) -> None:
        if not self.ativa:
            return
        self.ativa = False
        it = self.intencao
        if it.espera is not self or it not in self.agente.intencoes:
            return
        it.espera = None
        if not ok:
            self.agente._falhar(it, motivo)

    ao_cancelar = None        # o corpo pode registrar como interromper a ação (desistir / enquanto)

    def cancelar(self) -> None:
        if self.ativa and self.ao_cancelar is not None:
            self.ativa = False
            self.ao_cancelar()
        self.ativa = False


class Quadro:
    """Um plano em andamento dentro da intenção. ``objetivos``: os objetivos que este quadro
    representa (o dele e os das chamadas de cauda que o trouxeram até aqui)."""
    __slots__ = ("acoes", "i", "s", "objetivos", "manut")

    def __init__(self, acoes, s, objetivos, manut=()):
        self.acoes, self.i, self.s, self.objetivos = acoes, 0, s, objetivos
        self.manut = manut          # condição "enquanto" do plano: se deixar de valer, ele é largado


class Intencao:
    _contador = 0

    def __init__(self):
        self.quadros: list[Quadro] = []
        self.espera: Espera | None = None
        self.gatilho = None            # (op, nome, args) do evento que criou a intenção
        Intencao._contador += 1
        self.id = Intencao._contador   # ordem de criação (desistir só larga intenções mais antigas)

    def objetivo_atual(self):
        for q in reversed(self.quadros):
            if q.objetivos:
                return q.objetivos[-1]
        return None


# ---------------------------------------------------------------------------
# Agente em tempo de execução
# ---------------------------------------------------------------------------
class LogAgente(deque):
    """Log curto do agente que junta repetições: se a mesma linha voltou há pouco (entre as últimas 4),
    ela vai para o fim com a contagem, "quer !atender -> plano linha 7 (40 vezes)", em vez de encher o log."""
    JANELA = 4

    def __init__(self, maxlen=12):
        super().__init__(maxlen=maxlen)
        self._contagem: dict[str, int] = {}

    @staticmethod
    def base(linha: str) -> str:
        m = re.match(r"(.*) \((\d+) vezes\)$", linha)
        return m.group(1) if m else linha

    def append(self, linha):
        recentes = list(self)[-self.JANELA:]
        for antiga in reversed(recentes):
            if self.base(antiga) == linha:
                self.remove(antiga)
                n = self._contagem.get(linha, 1) + 1
                self._contagem[linha] = n
                super().append(f"{linha} ({n} vezes)")
                return
        self._contagem[linha] = 1
        if len(self._contagem) > 64:
            vivas = {self.base(l) for l in self}
            self._contagem = {k: v for k, v in self._contagem.items() if k in vivas}
        super().append(linha)


class Agente:
    def __init__(self, decl: A.Agente, sistema: "SistemaAgentes", nome: str | None = None):
        self.nome = nome or decl.nome
        self.modelo = decl.nome
        self.decl = decl
        self.sistema = sistema
        self.crencas: set[tuple] = set()
        self.fila: deque = deque()
        self.sprite = None            # preenchido pela ponte com a engine (versão antiga)
        self.corpo = None             # ComportamentoAgente que liga o agente a um GameObject
        self.vivo = True
        self.log: deque = LogAgente(maxlen=12)
        self.intencoes: list[Intencao] = []      # só no modo com intenções
        self.intencao_atual: Intencao | None = None
        self.origens: dict[tuple, str] = {}     # crença → agente que a contou (contar)
        self._fontes_removidas: dict[tuple, str] = {}   # para casar -b[fonte(F)] depois de remover
        self.regras: dict[tuple, list] = {}
        for r in decl.regras:
            self.regras.setdefault((r.cabeca.nome, r.cabeca.aridade), []).append(r)
        self.planos = sistema._planos_por_modelo.get(decl.nome)
        if self.planos is None:   # índice evento → planos, compartilhado entre instâncias
            self.planos = {}
            for p in decl.planos:
                chave = (p.evento.tipo, p.evento.literal.nome, p.evento.literal.aridade)
                self.planos.setdefault(chave, []).append(p)
            sistema._planos_por_modelo[decl.nome] = self.planos

    # --- base de crenças: cada alteração produz um evento (eq. 7) ----------
    def adicionar(self, nome: str, args: tuple = ()) -> bool:
        c = (nome, tuple(args))
        if c in self.crencas:
            return False
        self.crencas.add(c)
        self.fila.append(("+", c))
        return True

    def remover(self, nome: str, args: tuple = (), fonte: str | None = None) -> bool:
        """Tira a crença. ``fonte``: quem fez o agente deixar de acreditar (no evento -b[fonte(F)]):
        ele mesmo (eu), outro agente (desmentir) ou o jogo (percepcao)."""
        c = (nome, tuple(args))
        if c not in self.crencas:
            return False
        self.crencas.discard(c)
        if len(self._fontes_removidas) > 400:
            self._fontes_removidas.clear()
        self._fontes_removidas[c] = fonte or ("percepcao" if nome in self.sistema.nomes_percepcoes else "eu")
        self.origens.pop(c, None)
        self.fila.append(("-", c))
        return True

    def objetivo(self, nome: str, args: tuple = (), op: str = "+!") -> None:
        """Novo objetivo (+!nome) ou falha de um objetivo (-!nome). Objetivos não são crenças:
        só entram na fila de eventos."""
        self.fila.append((op, (nome, tuple(args))))

    # --- comunicação: mexer na mente de outro agente --------------------------
    def _comunicar(self, acao: A.AcaoComunicacao, s: dict) -> bool:
        """contar / desmentir / pedir. Devolve False se o destino não existe."""
        destino = avaliar(acao.destino, s)
        nome_dest = destino.nome if isinstance(destino, Simbolo) else str(destino)
        lit = acao.literal
        vals = tuple(_mostrar(a, s) for a in lit.args) if acao.ato == "consultar" else \
            tuple(avaliar(a, s) for a in lit.args)
        alvos = ([a for a in self.sistema.todos() if a is not self and a.vivo] if nome_dest == "todos"
                 else [a for a in [self.sistema.encontrar(nome_dest)] if a is not None])
        texto_lit = formatar_crenca((lit.nome, vals))
        if not alvos and nome_dest == "todos":
            return True                       # sozinho na loja: não há a quem contar
        if not alvos:
            self.sistema.registrar(self, f"{acao.ato}: o agente '{nome_dest}' não existe", tipo="erro")
            return False
        self.sistema.stats["mensagens"] = self.sistema.stats.get("mensagens", 0) + len(alvos)
        for alvo in alvos:
            if acao.ato == "contar":
                alvo.adicionar(lit.nome, vals)
                alvo.origens[(lit.nome, vals)] = self.nome
                verbo = "contou"
            elif acao.ato == "desmentir":
                alvo.remover(lit.nome, vals, fonte=self.nome)
                verbo = "desmentiu"
            elif acao.ato == "consultar":
                verbo = "consultou"
                self._responder(alvo, lit, s)
                continue
            else:
                alvo.objetivo(lit.nome, vals)
                verbo = "pediu"
            alvo.log.append(f"{self.nome} {verbo}: {'!' if acao.ato == 'pedir' else ''}{texto_lit}")
        self.sistema.registrar(self, f"{verbo} a {nome_dest}: {'!' if acao.ato == 'pedir' else ''}{texto_lit}",
                               tipo="mensagem")
        return True

    def _responder(self, alvo, lit: A.Literal, s: dict) -> None:
        """consultar: o alvo procura nas crenças (e regras) DELE tudo o que casa com a pergunta e conta
        cada resposta a quem perguntou. Sem resposta, nada chega (como o askAll do Jason)."""
        ligadas = {v.nome: s[v.nome] for v in _variaveis(lit) if v.nome in s}
        respostas = []
        for s2 in alvo._satisfaz([A.CondLiteral(lit)], ligadas):
            vals = tuple(avaliar(a, s2) for a in lit.args)
            if vals not in respostas:
                respostas.append(vals)
            if len(respostas) >= 20:
                break
        pergunta = formatar_crenca((lit.nome, tuple(_mostrar(a, ligadas) for a in lit.args)))
        if not respostas:
            alvo.log.append(f"{self.nome} consultou {pergunta}: não sei")
            self.log.append(f"{alvo.nome} não sabe")
            return
        for vals in respostas:
            c = (lit.nome, vals)
            self.adicionar(*c)
            self.origens[c] = alvo.nome
            self.log.append(f"{alvo.nome} respondeu: {formatar_crenca(c)}")
        alvo.log.append(f"respondeu a {self.nome}: {len(respostas)} resposta(s)")

    def fonte(self, c) -> str:
        """De onde veio a crença: o agente que contou, a percepção (o jogo) ou ele mesmo."""
        if c in self.origens:
            return self.origens[c]
        return "percepcao" if c[0] in self.sistema.nomes_percepcoes else "eu"

    def deducoes(self, maximo: int = 30) -> list[tuple]:
        """Tudo o que as regras deduzem agora (para o painel Mentes)."""
        saida = []
        for (nome, ar), regras in self.regras.items():
            lit = A.Literal(nome, [A.Variavel(f"_D{k}") for k in range(ar)])
            for s2 in self._por_regras(lit, {}, 0):
                c = (nome, tuple(s2[f"_D{k}"] for k in range(ar)))
                if c not in saida:
                    saida.append(c)
                if len(saida) >= maximo:
                    return saida
        return saida

    def acredita(self, nome: str, *args) -> bool:
        return (nome, tuple(args)) in self.crencas

    def crencas_com(self, nome: str, aridade: int):
        return [c for c in self.crencas if c[0] == nome and len(c[1]) == aridade]

    # --- consulta do contexto (gera todas as substituições que satisfazem) --
    def _satisfaz(self, conds: list, subst: dict, prof: int = 0):
        if not conds:
            yield subst
            return
        c, resto = conds[0], conds[1:]
        if isinstance(c, A.Verdadeiro):
            yield from self._satisfaz(resto, subst, prof)
        elif isinstance(c, A.Comparacao):
            a, b = avaliar(c.esq, subst), avaliar(c.dir, subst)
            try:
                ok = COMPARADORES[c.op](a, b)
            except TypeError:
                ok = False
            if ok:
                yield from self._satisfaz(resto, subst, prof)
        elif isinstance(c, A.CondLiteral):
            if c.negado:   # negação por falha (vale também para o que as regras deduzem)
                if next(self._casar(c, subst, prof), None) is None:
                    yield from self._satisfaz(resto, subst, prof)
            else:
                for s2 in self._casar(c, subst, prof):
                    yield from self._satisfaz(resto, s2, prof)

    def _casar(self, c: A.CondLiteral, subst: dict, prof: int):
        """Fatos da base de crenças e, depois, o que as regras deduzem. [fonte(F)] confere a origem."""
        lit = c.literal
        for crenca in sorted(self.crencas_com(lit.nome, lit.aridade), key=str):
            s2 = unificar(lit.args, crenca[1], subst)
            if s2 is not None and c.fonte is not None:
                s2 = unificar([c.fonte], (Simbolo(self.fonte(crenca)),), s2)
            if s2 is not None:
                yield s2
        if (lit.nome, lit.aridade) in self.regras:
            if c.fonte is not None:
                f = c.fonte
                if isinstance(f, A.Atomo) and f.nome != "eu":
                    return
                subst = unificar([f], (Simbolo("eu"),), subst) if isinstance(f, A.Variavel) else subst
                if subst is None:
                    return
            yield from self._por_regras(lit, subst, prof)

    def _por_regras(self, lit: A.Literal, subst: dict, prof: int):
        """Encadeamento para trás: lit vale se o corpo de alguma regra lit :- corpo vale."""
        if prof > 12:
            return
        conhecidos = []
        for a in lit.args:
            try:
                conhecidos.append(avaliar(a, subst))
            except ErroExecucao:
                conhecidos.append(_LIVRE)
        for regra in self.regras.get((lit.nome, lit.aridade), []):
            s0 = {}
            for h, v in zip(regra.cabeca.args, conhecidos):      # valores já sabidos ligam a cabeça
                if v is not _LIVRE and isinstance(h, A.Variavel) and h.nome != "_":
                    if s0.get(h.nome, v) != v:
                        s0 = None
                        break
                    s0[h.nome] = v
            if s0 is None:
                continue
            vistos = set()
            for s_corpo in self._satisfaz(regra.corpo, s0, prof + 1):
                try:
                    vals = tuple(avaliar(h, s_corpo) for h in regra.cabeca.args)
                except ErroExecucao:
                    continue
                if vals in vistos:
                    continue
                vistos.add(vals)
                s2 = unificar(lit.args, vals, subst)
                if s2 is not None:
                    yield s2

    # --- um passo do ciclo de raciocínio ------------------------------------
    def _escolher(self, op: str, nome: str, args: tuple):
        """O primeiro plano relevante cujo contexto vale: (plano, substituição) ou (None, None)."""
        for plano in self.planos.get((op, nome, len(args)), []):
            s = unificar(plano.evento.literal.args, args, {})
            if s is None:
                continue
            if plano.evento.fonte is not None:
                c = (nome, tuple(args))
                fonte = self._fontes_removidas.get(c, "eu") if op == "-" else self.fonte(c)
                s = unificar([plano.evento.fonte], (Simbolo(fonte),), s)
                if s is None:
                    continue
            s_ctx = next(self._satisfaz(plano.contexto, s), None)
            if s_ctx is not None:
                return plano, s_ctx
        return None, None

    def _escolher_quadro(self, op, nome, args, objetivos):
        plano, s = self._escolher(op, nome, args)
        return plano, (Quadro(plano.acoes, s, objetivos, plano.manutencao) if plano is not None else None)

    def passo(self) -> bool:
        """Processa UM evento da fila. Devolve False se a fila estava vazia."""
        if not self.fila:
            return False
        if self.sistema.intencoes:
            return self._passo_intencoes()
        op, (nome, args) = self.fila.popleft()
        self.sistema.stats["eventos"] += 1
        plano, s_ctx = self._escolher(op, nome, args)
        if plano is not None:
            self.sistema.registrar(self, f"{op}{formatar_crenca((nome, args))} -> plano linha {plano.pos.linha}")
            try:
                self._executar(plano, s_ctx)
            except ErroExecucao as e:   # erro em tempo de execução não derruba o jogo
                self.sistema.registrar(self, f"ERRO (linha {plano.pos.linha}): {e}", tipo="erro")
            return True
        if op == "+!":   # objetivo sem plano aplicável: o objetivo falha (como no Jason)
            self.sistema.registrar(self, f"nenhum plano aplicável para +!{formatar_crenca((nome, args))}",
                                   tipo="erro")
            sem_plano = getattr(self.sistema.ambiente, "sem_plano", None)
            if sem_plano:
                sem_plano(self, nome, args)
        return True

    def _executar(self, plano: A.Plano, s: dict) -> None:
        self.sistema.stats["planos"] += 1
        for acao in plano.acoes:
            if isinstance(acao, A.AcaoObjetivo):
                vals = tuple(avaliar(a, s) for a in acao.literal.args)
                # o ambiente pode decidir QUANDO o objetivo começa (ex.: o robô termina os comandos
                # anteriores); sem isso, o evento +!objetivo entra direto na fila.
                hook = getattr(self.sistema.ambiente, "objetivo", None)
                if hook is None or not hook(self, acao.literal.nome, vals):
                    self.objetivo(acao.literal.nome, vals)
                continue
            if isinstance(acao, A.AcaoComunicacao):
                self._comunicar(acao, s)
            elif isinstance(acao, A.AcaoDesistir):
                self.sistema.registrar(self, "desistir só funciona no modo com intenções")
            elif isinstance(acao, A.AcaoCrenca):
                self._mudar_crenca(acao, s)
            else:
                vals = [avaliar(a, s) for a in acao.args]
                self.sistema.stats["acoes"] += 1
                if acao.nome == "imprimir":
                    self.sistema.registrar(self, " ".join(v if isinstance(v, str) else formatar_valor(v)
                                                          for v in vals), tipo="print")
                else:
                    self.sistema.ambiente.executar(self, acao.nome, vals)

    def _mudar_crenca(self, acao: A.AcaoCrenca, s: dict) -> None:
        lit = acao.literal
        vals = tuple(avaliar(a, s) for a in lit.args)
        if acao.op == "+":
            self.adicionar(lit.nome, vals)
            self.origens.pop((lit.nome, vals), None)      # agora é ele mesmo que afirma
        elif acao.op == "-":
            self.remover(lit.nome, vals, fonte="eu")
        else:  # -+ : substitui todas as crenças com mesmo nome/aridade
            for _, antigos in self.crencas_com(lit.nome, lit.aridade):
                if antigos != vals:
                    self.remover(lit.nome, antigos, fonte="eu")
            self.adicionar(lit.nome, vals)

    # --- modo com intenções ----------------------------------------------------
    def _passo_intencoes(self) -> bool:
        op, (nome, args) = self.fila.popleft()
        self.sistema.stats["eventos"] += 1
        plano, s = self._escolher(op, nome, args)
        if plano is None:
            if op == "+!":
                self.sistema.registrar(self, f"nenhum plano aplicável para +!{formatar_crenca((nome, args))}",
                                       tipo="erro")
                sem_plano = getattr(self.sistema.ambiente, "sem_plano", None)
                if sem_plano:
                    sem_plano(self, nome, args)
            return True
        if len(self.intencoes) >= MAX_INTENCOES:
            self.sistema.registrar(self, f"intenções demais: {op}{formatar_crenca((nome, args))} ignorado",
                                   tipo="erro")
            return True
        self.sistema.registrar(self, f"{op}{formatar_crenca((nome, args))} -> plano linha {plano.pos.linha}")
        it = Intencao()
        it.gatilho = (op, nome, args)
        it.quadros.append(Quadro(plano.acoes, s, [(op, nome, args)] if op in ("+!", "-!") else [],
                                 plano.manutencao))
        self.intencoes.append(it)
        return True

    def esperar_acao(self) -> Espera | None:
        """Chamado pelo ambiente durante uma ação que vai demorar: a intenção fica parada até
        ``concluir``. Fora de uma intenção (modo antigo) devolve None."""
        it = self.intencao_atual
        if it is None:
            return None
        it.espera = Espera(self, it)
        return it.espera

    def parar_intencoes(self) -> None:
        for it in self.intencoes:
            if it.espera is not None:
                it.espera.cancelar()
        self.intencoes.clear()
        self.fila.clear()

    @staticmethod
    def _acao_mental(acao) -> bool:
        """Ações que só mexem na mente (mudar crenças, mandar mensagens, imprimir): não usam o corpo,
        então não precisam esperar a vez. Um subobjetivo (!g) espera: o plano dele é escolhido com as
        crenças da hora em que ele vai mesmo rodar."""
        return (isinstance(acao, (A.AcaoCrenca, A.AcaoComunicacao, A.AcaoDesistir))
                or (isinstance(acao, A.AcaoExterna) and acao.nome == "imprimir"))

    def avancar_intencoes(self, limite: int = 64) -> int:
        """A intenção da vez (a primeira) roda até esperar uma ação do corpo, acabar ou passar do limite.
        As outras também avançam, mas só enquanto PENSAM: param na primeira ação que usa o corpo e
        esperam a vez. Assim um recado (+crença de outro agente) é tratado na hora, mesmo com o
        agente no meio de outra tarefa (como as intenções intercaladas do Jason)."""
        self._checar_manutencao()
        n = self._avancar_da_vez(limite)
        for it in list(self.intencoes[1:]):
            while n < limite and it.espera is None and it in self.intencoes:
                if not it.quadros:
                    self.intencoes.remove(it)
                    break
                q = it.quadros[-1]
                if q.i >= len(q.acoes):
                    it.quadros.pop()
                    continue
                acao = q.acoes[q.i]
                if not self._acao_mental(acao):
                    break
                q.i += 1
                n += 1
                self.intencao_atual = it
                try:
                    self._acao_na_intencao(it, q, acao)
                except ErroExecucao as e:
                    self.sistema.registrar(self, f"ERRO (linha {acao.pos.linha if acao.pos else '?'}): {e}",
                                           tipo="erro")
                    self._falhar(it, "erro")
                finally:
                    self.intencao_atual = None
        if self.intencoes and self.intencoes[0].espera is None and n < limite:
            n += self._avancar_da_vez(limite - n)      # a da vez acabou: a próxima já começa
        return n

    def _checar_manutencao(self) -> None:
        """Condição "enquanto" de cada plano em andamento: se deixou de valer, o agente RECONSIDERA:
        larga esse plano (e o que ele chamou) e trata como falha do objetivo (-!g)."""
        for it in list(self.intencoes):
            for k, q in enumerate(it.quadros):
                if not q.manut:
                    continue
                if it.espera is None and all(q2.i >= len(q2.acoes) for q2 in it.quadros[k:]):
                    continue                  # o plano já fez tudo: não há o que reconsiderar
                if next(self._satisfaz(list(q.manut), dict(q.s)), None) is not None:
                    continue
                cond = " & ".join(map(str, q.manut))
                self._cancelar_espera(it)
                del it.quadros[k + 1:]
                q.i = len(q.acoes)
                self.intencao_atual = it
                try:
                    self._falhar(it, f"enquanto {cond} deixou de valer")
                finally:
                    self.intencao_atual = None
                break

    def _cancelar_espera(self, it) -> None:
        if it.espera is not None:
            it.espera.cancelar()
            it.espera = None

    def _desistir(self, acao: A.AcaoDesistir, s: dict) -> None:
        """desistir(g): larga toda intenção que está tentando alcançar g."""
        lit = acao.literal
        ligadas = {v.nome: s[v.nome] for v in _variaveis(lit) if v.nome in s}
        largadas = 0
        atual = self.intencao_atual
        for it in list(self.intencoes):
            if atual is not None and it is not atual and it.id > atual.id:
                continue                      # intenção que nasceu depois do desistir: fica
            if any(op == "+!" and nome == lit.nome and unificar(lit.args, args, ligadas) is not None
                   for q in it.quadros for op, nome, args in q.objetivos) or self._vai_tentar(it, lit, ligadas):
                self._cancelar_espera(it)
                it.quadros.clear()
                if it in self.intencoes and it is not self.intencao_atual:
                    self.intencoes.remove(it)
                largadas += 1
        texto = formatar_crenca((lit.nome, tuple(_mostrar(a, ligadas) for a in lit.args)))
        self.sistema.registrar(self, f"desistiu de !{texto}" + ("" if largadas else " (não estava tentando)"))

    @staticmethod
    def _vai_tentar(it, lit, ligadas) -> bool:
        """A próxima ação da intenção é !g (o objetivo ainda vai começar)?"""
        if not it.quadros:
            return False
        q = it.quadros[-1]
        if q.i >= len(q.acoes) or not isinstance(q.acoes[q.i], A.AcaoObjetivo):
            return False
        prox = q.acoes[q.i].literal
        if prox.nome != lit.nome or len(prox.args) != len(lit.args):
            return False
        try:
            vals = tuple(avaliar(a, q.s) for a in prox.args)
        except ErroExecucao:
            return False
        return unificar(lit.args, vals, ligadas) is not None

    def _avancar_da_vez(self, limite: int) -> int:
        n = 0
        while self.intencoes and n < limite:
            it = self.intencoes[0]
            if it.espera is not None:
                break
            if not it.quadros:
                self.intencoes.pop(0)
                continue
            q = it.quadros[-1]
            if q.i >= len(q.acoes):
                it.quadros.pop()
                continue
            acao = q.acoes[q.i]
            q.i += 1
            n += 1
            self.intencao_atual = it
            try:
                self._acao_na_intencao(it, q, acao)
            except ErroExecucao as e:
                self.sistema.registrar(self, f"ERRO (linha {acao.pos.linha if acao.pos else '?'}): {e}",
                                       tipo="erro")
                self._falhar(it, "erro")
            finally:
                self.intencao_atual = None
        return n

    def _acao_na_intencao(self, it: Intencao, q: Quadro, acao) -> None:
        if isinstance(acao, A.AcaoObjetivo):
            nome = acao.literal.nome
            vals = tuple(avaliar(a, q.s) for a in acao.literal.args)
            if q.i >= len(q.acoes):           # chamada de cauda: o plano atual já acabou
                it.quadros.pop()
                objetivos = q.objetivos
            else:
                objetivos = []
            nomes = [o[1] for o in objetivos]
            if nome in nomes:                 # recursão: o objetivo recomeça
                objetivos = objetivos[:nomes.index(nome)]
            objetivos = objetivos + [("+!", nome, vals)]
            plano, s = self._escolher("+!", nome, vals)
            manut = plano.manutencao if plano is not None else ()
            if plano is None:
                self.sistema.registrar(self, f"nenhum plano aplicável para +!{formatar_crenca((nome, vals))}",
                                       tipo="erro")
                it.quadros.append(Quadro([], {}, objetivos))
                self._falhar(it, "sem_plano")
                return
            self.sistema.registrar(self, f"+!{formatar_crenca((nome, vals))} -> plano linha {plano.pos.linha}")
            it.quadros.append(Quadro(plano.acoes, s, objetivos, manut))
        elif isinstance(acao, A.AcaoDesistir):
            self._desistir(acao, q.s)
        elif isinstance(acao, A.AcaoComunicacao):
            if not self._comunicar(acao, q.s):
                self._falhar(it, "destino")
        elif isinstance(acao, A.AcaoCrenca):
            self._mudar_crenca(acao, q.s)
        else:
            vals = [avaliar(a, q.s) for a in acao.args]
            self.sistema.stats["acoes"] += 1
            if acao.nome == "imprimir":
                self.sistema.registrar(self, " ".join(v if isinstance(v, str) else formatar_valor(v)
                                                      for v in vals), tipo="print")
                return
            r = self.sistema.ambiente.executar(self, acao.nome, vals)
            if r is False:
                self._falhar(it, None)

    def _falhar(self, it: Intencao, motivo: str | None) -> bool:
        """A falha sobe pelos objetivos da intenção até achar um plano -!g aplicável."""
        it.espera = None
        for k in range(len(it.quadros) - 1, -1, -1):
            q = it.quadros[k]
            for e in range(len(q.objetivos) - 1, -1, -1):
                op, nome, args = q.objetivos[e]
                if op != "+!":
                    continue
                plano, s = self._escolher("-!", nome, args)
                if plano is None:
                    continue
                self.sistema.registrar(self, f"-!{formatar_crenca((nome, args))}"
                                             f"{f' ({motivo})' if motivo else ''} -> plano linha {plano.pos.linha}")
                del it.quadros[k:]
                it.quadros.append(Quadro(plano.acoes, s, q.objetivos[:e] + [("-!", nome, args)],
                                         plano.manutencao))
                return True
        alvo = it.objetivo_atual()
        onde = f" em !{formatar_crenca((alvo[1], alvo[2]))}" if alvo else ""
        self.sistema.registrar(self, f"falhou{onde}{f' ({motivo})' if motivo else ''} e nenhum plano -! "
                                     f"tratou: o agente parou essa tarefa", tipo="erro")
        if it in self.intencoes:
            self.intencoes.remove(it)
        aviso = getattr(self.sistema.ambiente, "intencao_falhou", None)
        if aviso:
            aviso(self, motivo)
        return False

    def descrever_crencas(self) -> list[str]:
        return sorted(formatar_crenca(c) for c in self.crencas)


# ---------------------------------------------------------------------------
class AmbienteRegistro:
    """Ambiente padrão sem gráficos: só registra as ações (usado em testes/CLI)."""

    def __init__(self):
        self.acoes: list[tuple] = []

    def executar(self, agente, nome, args):
        self.acoes.append((agente.nome, nome, tuple(args)))


class SistemaAgentes:
    """Compila um programa da DSL e mantém os agentes executando."""

    def __init__(self, fonte: str, ambiente=None, acoes=None, percepcoes=None, alvos=(),
                 arquivo: str = "<fonte>", max_eventos_por_passo: int = 64, intencoes: bool = False):
        self.fonte = fonte
        self.intencoes = intencoes
        self.arquivo = arquivo
        self.ambiente = ambiente or AmbienteRegistro()
        self.max_eventos = max_eventos_por_passo
        self.stats = {"eventos": 0, "planos": 0, "acoes": 0, "mensagens": 0}
        self.log: deque = deque(maxlen=200)
        self.ao_registrar = None
        self.nomes_percepcoes = {k[0] for k in dict(percepcoes or {})}

        prog, erros = analisar(fonte)
        if erros:
            raise ErroCompilacao(erros)
        sem = AnalisadorSemantico(acoes, percepcoes, alvos)
        diags = sem.analisar(prog)
        self.avisos = [d for d in diags if d.gravidade == "aviso"]
        erros = [d for d in diags if d.gravidade == "erro"]
        if erros:
            raise ErroCompilacao(erros)
        self.programa = prog
        self.tabela = sem.tabela
        self._planos_por_modelo: dict[str, dict] = {}
        self.modelos: dict[str, A.Agente] = {d.nome: d for d in prog.agentes if d.eh_modelo}
        # "agente" = instância única criada no início; "modelo" = criado sob demanda.
        self.agentes: dict[str, Agente] = {d.nome: Agente(d, self) for d in prog.agentes if not d.eh_modelo}
        self.instancias: list[Agente] = []
        self._contador: dict[str, int] = {}

    def criar_instancia(self, modelo: str, nome: str | None = None) -> Agente:
        """Cria um agente a partir de um ``modelo``; as crenças iniciais geram eventos +b."""
        decl = self.modelos.get(modelo)
        if decl is None:
            raise KeyError(f"modelo '{modelo}' não existe no programa")
        n = self._contador[modelo] = self._contador.get(modelo, 0) + 1
        ag = Agente(decl, self, nome or f"{modelo}#{n}")
        for c in decl.crencas:
            ag.adicionar(c.nome, tuple(avaliar(a, {}) for a in c.args))
        self.instancias.append(ag)
        return ag

    def remover_instancia(self, ag: Agente) -> None:
        ag.vivo = False
        if ag in self.instancias:
            self.instancias.remove(ag)

    def encontrar(self, nome: str) -> Agente | None:
        """Agente vivo com esse nome (único ou instância de modelo)."""
        ag = self.agentes.get(nome)
        if ag is not None and ag.vivo:
            return ag
        return next((a for a in self.instancias if a.nome == nome and a.vivo), None)

    def todos(self) -> list[Agente]:
        return list(self.agentes.values()) + self.instancias

    def iniciar(self) -> None:
        """Carrega as crenças iniciais. Como no Jason, cada uma gera um evento +b."""
        for ag in self.agentes.values():
            for c in ag.decl.crencas:
                ag.adicionar(c.nome, tuple(avaliar(a, {}) for a in c.args))

    def passo(self) -> int:
        """Um ciclo para todos os agentes; processa até ``max_eventos`` eventos de cada."""
        total = 0
        for ag in self.todos():
            if not ag.vivo:
                continue
            n = 0
            while n < self.max_eventos and ag.passo():
                n += 1
            if self.intencoes:
                n += ag.avancar_intencoes()
            total += n
        return total

    def executar_ate_estabilizar(self, limite: int = 10_000) -> int:
        total = 0
        while total < limite:
            n = self.passo()
            if n == 0:
                break
            total += n
        return total

    def registrar(self, agente, texto: str, tipo: str = "evento") -> None:
        linha = f"[{agente.nome}] {texto}"
        self.log.append(linha)
        agente.log.append(texto)
        if self.ao_registrar:
            self.ao_registrar(linha, tipo)

    def formatar_avisos(self) -> list[str]:
        return [d.formatar(self.fonte, self.arquivo) for d in self.avisos]


def compilar(fonte: str, **kw) -> SistemaAgentes:
    return SistemaAgentes(fonte, **kw)


__all__ = ["SistemaAgentes", "Agente", "Simbolo", "AmbienteRegistro", "compilar",
           "Diagnostico", "ErroCompilacao", "ErroExecucao", "formatar_crenca"]
