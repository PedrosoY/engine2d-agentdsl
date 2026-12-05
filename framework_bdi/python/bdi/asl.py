"""Leitor de AgentSpeak (.asl): o MESMO arquivo serve para a versão em Python e em C++.

O que dá para escrever (a sintaxe do Jason):

    // comentário de linha        /* comentário de bloco */
    bateria_minima(20).                                  crença inicial
    !limpar_casa.                                        objetivo inicial
    tem_bateria :- bateria(B) & B >= 20.                 regra (crença deduzida)

    @rotulo +!limpar(C) : sujo(C) & tem_bateria <- aspirar(C); !limpar(C).
    gatilhos:   +b  -b  +!g  -!g      (com fonte: +pedido(X)[source(A)])
    contexto:   literal, not literal, &, |, ( ), true, false,
                X > 3, X >= 3, X < 3, X <= 3, X == 3, X \\== 3, X = expressão
    corpo:      acao(...)             ação no ambiente (um método com o mesmo nome)
                +b   -b   -+b         crer, esquecer, trocar (tira b(_) e põe o novo)
                !g   !!g   ?b         subobjetivo, objetivo novo em paralelo, consulta
                X = expressão         conta: + - * / div mod e math.abs/min/max/sqrt/floor/ceil/round
                .print(...)  .send(agente, tell|untell|achieve, literal)  .broadcast(tell, literal)
                .drop_intention(g)  .abolish(b)  .my_name(N)  .fail  true

Um literal do contexto vale se: (1) há uma crença que encaixa, ou (2) uma regra
com esse nome vale, ou (3) o ambiente tem um MÉTODO com esse nome que devolve True
(ex.: tem_bateria -> def tem_bateria(self, agente)).

Por dentro: o texto vira tokens (lexer), os tokens viram uma árvore (parser) e a
árvore vira Planos da biblioteca (instalar). A versão em C++ (cpp/src/asl.cpp)
segue os mesmos passos, com os mesmos nomes.
"""

import math
import os

from .crencas import Crenca, eh_variavel, formatar_termo, substituir, termos_iguais, unificar
from .planos import Passo, Plano, interno, sempre


class ErroASL(Exception):
    """Erro no .asl (ou entre o .asl e o ambiente), com arquivo e linha."""


# =============================================================================================
# 1. LEXER: texto -> tokens
# =============================================================================================
SIMBOLOS = ["\\==", "<-", ":-", "-+", "!!", "<=", ">=", "==",
            "+", "-", "*", "/", "(", ")", "[", "]", ",", ";", ":", "&", "|", "=", "<", ">",
            "!", ".", "@", "?"]


class Token:
    def __init__(self, tipo, texto, linha, coluna, colado, posicao=0):
        self.tipo = tipo            # "atomo", "var", "numero", "texto", "simbolo" ou "fim"
        self.texto = texto
        self.linha = linha
        self.coluna = coluna
        self.colado = colado        # True se não há espaço antes (para .send e math.abs)
        self.posicao = posicao      # onde começa no texto do arquivo


def separar_tokens(fonte, arquivo):
    tokens = []
    i, linha, inicio_da_linha = 0, 1, 0
    colado = False
    while i < len(fonte):
        c = fonte[i]
        if c == "\n":
            linha += 1
            inicio_da_linha = i + 1
            i += 1
            colado = False
            continue
        if c in " \t\r":
            i += 1
            colado = False
            continue
        if fonte.startswith("//", i):
            while i < len(fonte) and fonte[i] != "\n":
                i += 1
            continue
        if fonte.startswith("/*", i):
            fim = fonte.find("*/", i + 2)
            if fim < 0:
                raise ErroASL(f"{arquivo}:{linha}: comentário /* sem */")
            linha += fonte.count("\n", i, fim)
            if "\n" in fonte[i:fim]:
                inicio_da_linha = fonte.rfind("\n", i, fim) + 1
            i = fim + 2
            colado = False
            continue
        coluna = i - inicio_da_linha + 1
        if c.isalpha() or c == "_":
            j = i
            while j < len(fonte) and (fonte[j].isalnum() or fonte[j] == "_"):
                j += 1
            palavra = fonte[i:j]
            tipo = "var" if (palavra[0].isupper() or palavra[0] == "_") else "atomo"
            tokens.append(Token(tipo, palavra, linha, coluna, colado, i))
            i = j
        elif c.isdigit():
            j = i
            while j < len(fonte) and fonte[j].isdigit():
                j += 1
            if j + 1 < len(fonte) and fonte[j] == "." and fonte[j + 1].isdigit():
                j += 1
                while j < len(fonte) and fonte[j].isdigit():
                    j += 1
            tokens.append(Token("numero", fonte[i:j], linha, coluna, colado, i))
            i = j
        elif c == '"':
            j = i + 1
            while j < len(fonte) and fonte[j] != '"' and fonte[j] != "\n":
                j += 1
            if j >= len(fonte) or fonte[j] != '"':
                raise ErroASL(f"{arquivo}:{linha}:{coluna}: texto sem as aspas do fim")
            tokens.append(Token("texto", fonte[i + 1:j], linha, coluna, colado, i))
            i = j + 1
        else:
            simbolo = next((s for s in SIMBOLOS if fonte.startswith(s, i)), None)
            if simbolo is None:
                raise ErroASL(f"{arquivo}:{linha}:{coluna}: caractere inesperado '{c}'")
            tokens.append(Token("simbolo", simbolo, linha, coluna, colado, i))
            i += len(simbolo)
        colado = True
    tokens.append(Token("fim", "fim do arquivo", linha, 1, False, len(fonte)))
    return tokens


# =============================================================================================
# 2. PARSER: tokens -> árvore
# =============================================================================================
# Expressões (argumentos, contas)
class Numero:
    def __init__(self, valor):
        self.valor = valor


class Texto:
    def __init__(self, valor):
        self.valor = valor


class Variavel:
    def __init__(self, nome):
        self.nome = nome


class Literal:
    """nome, nome(args) ou nome(args)[source(F)]. Também é o átomo sem argumentos."""

    def __init__(self, nome, argumentos, fonte, linha):
        self.nome = nome
        self.argumentos = argumentos
        self.fonte = fonte          # expressão (Variavel ou Literal) ou None
        self.linha = linha


class Conta:
    def __init__(self, operador, esquerda, direita):
        self.operador = operador    # + - * / div mod
        self.esquerda = esquerda
        self.direita = direita


class Funcao:
    def __init__(self, nome, argumentos):
        self.nome = nome            # math.abs ...
        self.argumentos = argumentos


# Contexto
class E:
    def __init__(self, esquerda, direita):
        self.esquerda, self.direita = esquerda, direita


class Ou:
    def __init__(self, esquerda, direita):
        self.esquerda, self.direita = esquerda, direita


class Nao:
    def __init__(self, condicao):
        self.condicao = condicao


class Constante:
    def __init__(self, valor):
        self.valor = valor          # true / false


class Comparacao:
    def __init__(self, operador, esquerda, direita):
        self.operador = operador    # < <= > >= == \== =
        self.esquerda = esquerda
        self.direita = direita


# Corpo: cada passo é ("tipo", ...) com a linha no fim
class PlanoLido:
    def __init__(self, rotulo, tipo, gatilho, contexto, corpo, linha, texto=""):
        self.texto = texto          # o plano como estava escrito (sem quebras de linha)
        self.rotulo = rotulo
        self.tipo = tipo            # "+", "-", "+!" ou "-!"
        self.gatilho = gatilho      # Literal
        self.contexto = contexto    # árvore do contexto ou None
        self.corpo = corpo          # lista de passos
        self.linha = linha


class Regra:
    def __init__(self, cabeca, corpo, texto=""):
        self.cabeca = cabeca        # Literal
        self.corpo = corpo          # árvore do contexto
        self.texto = texto          # a regra como estava escrita (para salvar_asl)


ACOES_INTERNAS = {".print", ".send", ".broadcast", ".drop_intention", ".my_name", ".fail", ".abolish"}
COMPARADORES = {"<", "<=", ">", ">=", "==", "\\==", "="}


class Parser:
    def __init__(self, tokens, arquivo, fonte=""):
        self.fonte = fonte
        self.tokens = tokens
        self.posicao = 0
        self.arquivo = arquivo

    # ----- ajudantes -----------------------------------------------------------------
    def atual(self, adiante=0):
        return self.tokens[min(self.posicao + adiante, len(self.tokens) - 1)]

    def eh(self, texto, adiante=0):
        token = self.atual(adiante)
        return token.tipo in ("simbolo", "atomo") and token.texto == texto

    def avancar(self):
        token = self.atual()
        self.posicao += 1
        return token

    def erro(self, mensagem, token=None):
        token = token or self.atual()
        return ErroASL(f"{self.arquivo}:{token.linha}:{token.coluna}: {mensagem}"
                       f" (achei '{token.texto}')")

    def esperar(self, texto, mensagem):
        if not self.eh(texto):
            raise self.erro(mensagem)
        return self.avancar()

    # ----- arquivo inteiro ---------------------------------------------------------------
    def programa(self):
        programa = Programa(self.arquivo)
        while self.atual().tipo != "fim":
            if self.eh("@") or self.eh("+") or self.eh("-"):
                programa.planos.append(self.plano())
            elif self.eh("!"):
                self.avancar()
                programa.objetivos.append(self.literal())
                self.esperar(".", "esperava '.' depois do objetivo inicial")
            elif self.atual().tipo == "atomo":
                primeiro = self.atual()
                cabeca = self.literal()
                if self.eh(":-"):
                    self.avancar()
                    corpo = self.contexto()
                    ponto = self.esperar(".", "esperava '.' no fim da regra")
                    texto = " ".join(self.fonte[primeiro.posicao:ponto.posicao + 1].split())
                    programa.regras.append(Regra(cabeca, corpo, texto))
                else:
                    self.esperar(".", "esperava '.' no fim da crença")
                    programa.crencas.append(cabeca)
            else:
                raise self.erro("esperava uma crença, um !objetivo ou um plano (+!g, +b...)")
        return programa

    def plano(self):
        primeiro = self.atual()
        rotulo = None
        if self.eh("@"):
            self.avancar()
            rotulo = self.avancar().texto
        inicio = self.avancar()                       # + ou -
        tipo = inicio.texto
        if self.eh("!"):
            self.avancar()
            tipo += "!"
        elif self.eh("?"):
            raise self.erro("gatilhos de consulta (+?g) não são aceitos")
        gatilho = self.literal()
        contexto = None
        if self.eh(":"):
            self.avancar()
            contexto = self.contexto()
        corpo = []
        if self.eh("<-"):
            self.avancar()
            corpo = self.corpo()
        ponto = self.esperar(".", "esperava '.' no fim do plano")
        texto = " ".join(self.fonte[primeiro.posicao:ponto.posicao + 1].split())
        return PlanoLido(rotulo, tipo, gatilho, contexto, corpo, inicio.linha, texto)

    # ----- literal e expressões ------------------------------------------------------------
    def literal(self):
        token = self.atual()
        if token.tipo != "atomo":
            raise self.erro("esperava um nome começando com letra minúscula")
        expressao = self.primario()
        if not isinstance(expressao, Literal):
            raise self.erro("esperava um literal", token)
        return expressao

    def argumentos(self):
        self.esperar("(", "esperava '('")
        lista = []
        if not self.eh(")"):
            lista.append(self.expressao())
            while self.eh(","):
                self.avancar()
                lista.append(self.expressao())
        self.esperar(")", "esperava ')' ou ','")
        return lista

    def expressao(self):
        esquerda = self.produto()
        while self.eh("+") or self.eh("-"):
            operador = self.avancar().texto
            esquerda = Conta(operador, esquerda, self.produto())
        return esquerda

    def produto(self):
        esquerda = self.unario()
        while self.eh("*") or self.eh("/") or self.eh("div") or self.eh("mod"):
            operador = self.avancar().texto
            esquerda = Conta(operador, esquerda, self.unario())
        return esquerda

    def unario(self):
        if self.eh("-"):
            self.avancar()
            return Conta("-", Numero(0), self.unario())
        return self.primario()

    def primario(self):
        token = self.atual()
        if token.tipo == "numero":
            self.avancar()
            return Numero(float(token.texto) if "." in token.texto else int(token.texto))
        if token.tipo == "texto":
            self.avancar()
            return Texto(token.texto)
        if token.tipo == "var":
            self.avancar()
            return Variavel(token.texto)
        if self.eh("("):
            self.avancar()
            dentro = self.expressao()
            self.esperar(")", "esperava ')'")
            return dentro
        if token.tipo == "atomo":
            self.avancar()
            nome = token.texto
            # math.abs: nome, ponto e nome, tudo colado
            if self.eh(".") and self.atual().colado and self.atual(1).tipo == "atomo" and self.atual(1).colado:
                self.avancar()
                nome += "." + self.avancar().texto
                return Funcao(nome, self.argumentos())
            argumentos = self.argumentos() if (self.eh("(") and self.atual().colado) else []
            fonte = None
            if self.eh("[") and self.atual().colado:
                self.avancar()
                if not self.eh("source"):
                    raise self.erro("só a anotação source(...) é aceita")
                self.avancar()
                self.esperar("(", "esperava '(' depois de source")
                fonte = self.primario()
                self.esperar(")", "esperava ')'")
                self.esperar("]", "esperava ']'")
            return Literal(nome, argumentos, fonte, token.linha)
        raise self.erro("esperava um valor (número, \"texto\", Variavel ou nome)")

    # ----- contexto -----------------------------------------------------------------------
    def contexto(self):
        esquerda = self.contexto_e()
        while self.eh("|"):
            self.avancar()
            esquerda = Ou(esquerda, self.contexto_e())
        return esquerda

    def contexto_e(self):
        esquerda = self.contexto_nao()
        while self.eh("&"):
            self.avancar()
            esquerda = E(esquerda, self.contexto_nao())
        return esquerda

    def contexto_nao(self):
        if self.eh("not"):
            self.avancar()
            return Nao(self.contexto_nao())
        if self.eh("("):
            self.avancar()
            dentro = self.contexto()
            self.esperar(")", "esperava ')'")
            return dentro
        if self.eh("true") or self.eh("false"):
            return Constante(self.avancar().texto == "true")
        token = self.atual()
        esquerda = self.expressao()
        if self.atual().tipo == "simbolo" and self.atual().texto in COMPARADORES:
            operador = self.avancar().texto
            return Comparacao(operador, esquerda, self.expressao())
        if not isinstance(esquerda, Literal):
            raise self.erro("esperava um literal ou uma comparação (X > 3)", token)
        return esquerda

    # ----- corpo --------------------------------------------------------------------------
    def corpo(self):
        passos = [self.passo()]
        while self.eh(";"):
            self.avancar()
            passos.append(self.passo())
        return [p for p in passos if p is not None]

    def passo(self):
        token = self.atual()
        for simbolo in ("!!", "!", "?", "-+", "+", "-"):
            if self.eh(simbolo):
                self.avancar()
                return (simbolo, self.literal(), token.linha)
        if self.eh(".") and self.atual(1).tipo == "atomo" and self.atual(1).colado:
            self.avancar()
            nome = "." + self.avancar().texto
            if nome not in ACOES_INTERNAS:
                raise self.erro("ação interna desconhecida " + nome +
                                " (aceitas: " + ", ".join(sorted(ACOES_INTERNAS)) + ")", token)
            argumentos = self.argumentos() if self.eh("(") else []
            return ("interna", nome, argumentos, token.linha)
        if token.tipo == "var":
            self.avancar()
            self.esperar("=", "esperava '=' depois da variável")
            return ("=", Variavel(token.texto), self.expressao(), token.linha)
        if self.eh("true"):
            self.avancar()
            return None
        return ("acao", self.literal(), token.linha)


# =============================================================================================
# 3. AVALIAR: contas e contexto (com as crenças do agente, as regras e o ambiente)
# =============================================================================================
class NaoLigada(Exception):
    """Uma conta usou uma variável que ainda não tem valor."""


def avaliar(expressao, ligacoes):
    """Valor de uma expressão: número, texto ou nome (átomo)."""
    if isinstance(expressao, (Numero, Texto)):
        return expressao.valor
    if isinstance(expressao, Variavel):
        if expressao.nome not in ligacoes:
            raise NaoLigada(expressao.nome)
        return ligacoes[expressao.nome]
    if isinstance(expressao, Literal):
        if expressao.argumentos:
            raise ErroASL(f"linha {expressao.linha}: {expressao.nome}(...) não é um valor")
        return expressao.nome
    if isinstance(expressao, Funcao):
        valores = [avaliar(a, ligacoes) for a in expressao.argumentos]
        return chamar_funcao(expressao.nome, valores)
    a = avaliar(expressao.esquerda, ligacoes)
    b = avaliar(expressao.direita, ligacoes)
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise ErroASL("conta com algo que não é número: " + formatar_termo(a) + " " +
                      expressao.operador + " " + formatar_termo(b))
    if expressao.operador == "+":
        return a + b
    if expressao.operador == "-":
        return a - b
    if expressao.operador == "*":
        return a * b
    if expressao.operador == "/":
        return a / b
    if expressao.operador == "div":
        return int(a // b)
    return a - b * math.floor(a / b)                 # mod


def chamar_funcao(nome, valores):
    funcoes = {
        "math.abs": lambda x: abs(x),
        "math.min": lambda x, y: min(x, y),
        "math.max": lambda x, y: max(x, y),
        "math.sqrt": lambda x: math.sqrt(x),
        "math.floor": lambda x: math.floor(x),
        "math.ceil": lambda x: math.ceil(x),
        "math.round": lambda x: math.floor(x + 0.5),
    }
    if nome not in funcoes:
        raise ErroASL("função desconhecida " + nome + " (aceitas: " + ", ".join(funcoes) + ")")
    return funcoes[nome](*valores)


def para_termo(expressao, ligacoes):
    """Argumento de um literal para a biblioteca: variável livre fica como nome ("C")."""
    if isinstance(expressao, Variavel):
        return ligacoes.get(expressao.nome, expressao.nome)
    return avaliar(expressao, ligacoes)


def comparar(operador, a, b):
    if operador == "==":
        return termos_iguais(a, b)
    if operador == "\\==":
        return not termos_iguais(a, b)
    if isinstance(a, (int, float)) != isinstance(b, (int, float)):
        return False
    return {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[operador]


class Resolvedor:
    """Acha as respostas de um contexto: cada resposta é um conjunto de ligações."""

    def __init__(self, agente):
        self.agente = agente
        self.regras = agente.regras

    def respostas(self, no, ligacoes):
        if isinstance(no, E):
            resultado = []
            for parcial in self.respostas(no.esquerda, ligacoes):
                resultado += self.respostas(no.direita, parcial)
            return resultado
        if isinstance(no, Ou):
            return self.respostas(no.esquerda, ligacoes) + self.respostas(no.direita, ligacoes)
        if isinstance(no, Nao):
            return [] if self.respostas(no.condicao, ligacoes) else [ligacoes]
        if isinstance(no, Constante):
            return [ligacoes] if no.valor else []
        if isinstance(no, Comparacao):
            return self.comparacao(no, ligacoes)
        return self.literal(no, ligacoes)

    def comparacao(self, no, ligacoes):
        if no.operador == "=":
            for livre, outro in ((no.esquerda, no.direita), (no.direita, no.esquerda)):
                if isinstance(livre, Variavel) and livre.nome not in ligacoes:
                    try:
                        valor = avaliar(outro, ligacoes)
                    except NaoLigada:
                        return []
                    return [dict(ligacoes, **{livre.nome: valor})]
            operador = "=="
        else:
            operador = no.operador
        try:
            a, b = avaliar(no.esquerda, ligacoes), avaliar(no.direita, ligacoes)
        except NaoLigada:
            return []
        return [ligacoes] if comparar(operador, a, b) else []

    def literal(self, no, ligacoes):
        try:
            padrao = Crenca(no.nome, [para_termo(a, ligacoes) for a in no.argumentos])
        except NaoLigada:
            return []
        resultado = []
        # (1) crenças
        for crenca in self.agente.crencas.todas():
            resposta = unificar(padrao, crenca, ligacoes)
            if resposta is not None and no.fonte is not None:
                fonte = para_termo(no.fonte, resposta)
                resposta = unificar(Crenca("f", [fonte]), Crenca("f", [crenca.fonte]), resposta)
            if resposta is not None:
                resultado.append(resposta)
        # (2) regras
        for regra in self.regras:
            if regra.cabeca.nome == no.nome and len(regra.cabeca.argumentos) == len(no.argumentos):
                resultado += self.regra(regra, padrao, ligacoes)
        # (3) condição do ambiente (um método com esse nome)
        ambiente = self.agente.ambiente
        if ambiente is not None and ambiente.metodo(no.nome) is not None:
            if not any(eh_variavel(a) for a in padrao.argumentos):
                if ambiente.avaliar_condicao(self.agente, no.nome, padrao.argumentos):
                    resultado.append(ligacoes)
        return resultado

    def regra(self, regra, pergunta, ligacoes):
        """cabeca :- corpo. As variáveis da regra vivem só dentro dela."""
        escopo = {}
        devolver = []                       # (variável da regra, variável livre da pergunta)
        fixar = []                          # (variável livre da pergunta, valor da cabeça)
        for cabeca, termo in zip(regra.cabeca.argumentos, pergunta.argumentos):
            livre = eh_variavel(termo)
            if isinstance(cabeca, Variavel):
                if livre:
                    devolver.append((cabeca.nome, termo))
                elif cabeca.nome in escopo and not termos_iguais(escopo[cabeca.nome], termo):
                    return []
                else:
                    escopo[cabeca.nome] = termo
            else:
                valor = avaliar(cabeca, {})
                if livre:
                    fixar.append((termo, valor))
                elif not termos_iguais(valor, termo):
                    return []
        resultado = []
        for resposta in self.respostas(regra.corpo, escopo):
            novas = dict(ligacoes)
            pares = [(v, resposta[r]) for r, v in devolver if r in resposta] + fixar
            if all(novas.setdefault(v, valor) == valor for v, valor in pares if v != "_"):
                resultado.append(novas)
        return resultado


# =============================================================================================
# 4. INSTALAR: árvore -> crenças, Planos e objetivos de um Agente
# =============================================================================================
class Programa:
    """O que um .asl declarou. instalar(agente) põe tudo no agente."""

    def __init__(self, arquivo):
        self.arquivo = arquivo
        self.crencas = []
        self.objetivos = []
        self.regras = []
        self.planos = []

    def instalar(self, agente):
        """Põe no agente as crenças, as regras, os planos e os objetivos iniciais."""
        agente.regras.extend(self.regras)
        resolvedor = Resolvedor(agente)
        for literal in self.crencas:
            agente.adicionar_crenca(self.fato(literal))
        for lido in self.planos:
            plano = self.montar_plano(lido, resolvedor)
            plano.texto_original = lido.texto
            plano.rotulo = lido.rotulo
            agente.adicionar_plano(plano)
            for passo in lido.corpo:
                if passo[0] == "acao":
                    onde = self.arquivo + ":" + str(passo[1].linha)
                    agente.acoes_usadas.append((passo[1].nome, len(passo[1].argumentos), onde))
        if agente.ambiente is not None:
            agente.ambiente.verificar_acoes(agente)
        for literal in self.objetivos:
            agente.adicionar_objetivo(self.fato(literal))

    def fato(self, literal):
        try:
            return Crenca(literal.nome, [avaliar(a, {}) for a in literal.argumentos])
        except NaoLigada as erro:
            raise ErroASL(f"{self.arquivo}:{literal.linha}: crença e objetivo iniciais não podem ter "
                          f"variável ({erro})")

    def montar_plano(self, lido, resolvedor):
        gatilho = Crenca(lido.gatilho.nome, [self.termo_simples(a, lido) for a in lido.gatilho.argumentos])
        contexto = sempre
        if lido.contexto is not None:
            arvore = lido.contexto

            def contexto(crencas, ligacoes):
                respostas = resolvedor.respostas(arvore, ligacoes)
                return respostas[0] if respostas else None
        fonte = None
        if lido.gatilho.fonte is not None:
            fonte = self.termo_simples(lido.gatilho.fonte, lido)
        corpo = []
        contador = [0]
        for passo in lido.corpo:
            corpo += self.montar_passo(passo, resolvedor, contador)
        return Plano(lido.tipo, gatilho, contexto, corpo, fonte)

    def termo_simples(self, expressao, lido):
        if isinstance(expressao, Variavel):
            return expressao.nome
        try:
            return avaliar(expressao, {})
        except NaoLigada:
            raise ErroASL(f"{self.arquivo}:{lido.linha}: no gatilho, use só nomes, números e variáveis")

    def argumentos_da_biblioteca(self, literal, contador):
        """Argumentos simples vão direto; uma conta (B - 20) vira uma variável _E1 calculada antes."""
        antes, termos = [], []
        for argumento in literal.argumentos:
            if isinstance(argumento, (Numero, Texto, Variavel)) or (
                    isinstance(argumento, Literal) and not argumento.argumentos):
                termos.append(para_termo(argumento, {}) if not isinstance(argumento, Variavel)
                              else argumento.nome)
            else:
                contador[0] += 1
                nome = "_E" + str(contador[0])
                antes.append(passo_de_conta(Variavel(nome), argumento))
                termos.append(nome)
        return antes, termos

    def montar_passo(self, passo, resolvedor, contador):
        tipo = passo[0]
        if tipo == "=":
            return [passo_de_conta(passo[1], passo[2])]
        if tipo == "interna":
            return self.montar_interna(passo[1], passo[2], passo[3], resolvedor, contador)
        literal = passo[1]
        antes, termos = self.argumentos_da_biblioteca(literal, contador)
        if tipo == "acao":
            return antes + [Passo("fazer", Crenca(literal.nome, termos))]
        if tipo == "+":
            return antes + [Passo("+", Crenca(literal.nome, termos))]
        if tipo == "-":
            return antes + [Passo("-", Crenca(literal.nome, termos))]
        if tipo == "-+":
            return antes + [Passo("-", Crenca(literal.nome, ["_"] * len(termos))),
                            Passo("+", Crenca(literal.nome, termos))]
        if tipo == "!":
            return antes + [Passo("!", Crenca(literal.nome, termos))]
        modelo = Crenca(literal.nome, termos)
        if tipo == "!!":
            def novo_objetivo(agente, ligacoes):
                agente.adicionar_objetivo(substituir(modelo, ligacoes))
                return ligacoes
            return antes + [interno("!!" + literal.nome, novo_objetivo)]

        # "?": consulta (crenças, regras e condições), liga as variáveis ou falha
        def consultar(agente, ligacoes):
            respostas = resolvedor.respostas(literal, ligacoes)
            return respostas[0] if respostas else None
        return antes + [interno("?" + literal.nome, consultar)]

    def montar_interna(self, nome, argumentos, linha, resolvedor, contador):
        def precisa(quantos):
            if len(argumentos) != quantos:
                raise ErroASL(f"{self.arquivo}:{linha}: {nome} precisa de {quantos} argumento(s)")

        if nome == ".print":
            def imprimir(agente, ligacoes):
                partes = []
                for argumento in argumentos:
                    try:
                        partes.append(texto_de(argumento, ligacoes))
                    except NaoLigada as erro:
                        partes.append(str(erro))
                print("[" + agente.nome + "] " + "".join(partes))
                return ligacoes
            return [interno(".print", imprimir)]
        if nome == ".fail":
            return [interno(".fail", lambda agente, ligacoes: None)]
        if nome == ".my_name":
            precisa(1)
            return [passo_de_conta(argumentos[0], None, nome_do_agente=True)]
        if nome == ".drop_intention":
            precisa(1)
            antes, termos = self.argumentos_da_biblioteca(argumentos[0], contador)
            return antes + [Passo("desistir", Crenca(argumentos[0].nome, termos))]
        if nome == ".abolish":
            precisa(1)
            antes, termos = self.argumentos_da_biblioteca(argumentos[0], contador)
            return antes + [Passo("esquecer_todas", Crenca(argumentos[0].nome, termos))]
        if nome == ".broadcast":
            precisa(2)
            argumentos_do_send = [None] + argumentos
        else:  # .send
            precisa(3)
            argumentos_do_send = argumentos
        destino, performativa, conteudo = argumentos_do_send
        if not (isinstance(performativa, Literal) and performativa.nome in ("tell", "untell", "achieve")):
            raise ErroASL(f"{self.arquivo}:{linha}: {nome} aceita tell, untell ou achieve")
        if not isinstance(conteudo, Literal):
            raise ErroASL(f"{self.arquivo}:{linha}: o conteúdo de {nome} tem que ser um literal")
        antes, termos = self.argumentos_da_biblioteca(conteudo, contador)
        modelo = Crenca(conteudo.nome, termos)
        tipo_de_envio = performativa.nome

        def enviar(agente, ligacoes):
            mensagem = substituir(modelo, ligacoes)
            if destino is None:                             # .broadcast: todos os outros
                destinos = [a.nome for a in agente.ambiente.agentes if a is not agente] \
                    if agente.ambiente is not None else []
            else:
                try:
                    destinos = [formatar_termo(avaliar(destino, ligacoes))]
                except NaoLigada:
                    return None
            for nome_destino in destinos:
                if not enviar_mensagem(agente, nome_destino, tipo_de_envio, mensagem):
                    return None
            return ligacoes
        return antes + [interno(nome, enviar)]


def enviar_mensagem(agente, destino, tipo, mensagem):
    """tell passa pelo Ambiente.entregar (que pode ir pela rede); untell e achieve são na memória."""
    if tipo == "tell":
        return agente.contar(destino, mensagem)
    outro = agente.ambiente.buscar_agente(destino) if agente.ambiente is not None else None
    if outro is None:
        return False
    if tipo == "untell":
        outro.anotar("esqueceu " + mensagem.texto() + " a pedido de " + agente.nome)
        outro.remover_crenca(mensagem)
    else:
        outro.anotar("recebeu o pedido !" + mensagem.texto() + " de " + agente.nome)
        outro.adicionar_objetivo(Crenca(mensagem.predicado, mensagem.argumentos, agente.nome))
    return True


def texto_de(expressao, ligacoes):
    """Para o .print: textos sem aspas, números como 20 (não 20.0), literais como b(1, 2)."""
    if isinstance(expressao, Literal) and expressao.argumentos:
        return expressao.nome + "(" + ", ".join(texto_de(a, ligacoes) for a in expressao.argumentos) + ")"
    return formatar_termo(avaliar(expressao, ligacoes))


def passo_de_conta(variavel, expressao, nome_do_agente=False):
    """X = expressão (ou .my_name(X)): liga X ao valor; se X já tem valor, confere se é igual."""
    def calcular(agente, ligacoes):
        try:
            valor = agente.nome if nome_do_agente else avaliar(expressao, ligacoes)
        except NaoLigada:
            return None
        if not isinstance(variavel, Variavel):
            return ligacoes if termos_iguais(avaliar(variavel, ligacoes), valor) else None
        if variavel.nome in ligacoes:
            return ligacoes if termos_iguais(ligacoes[variavel.nome], valor) else None
        return dict(ligacoes, **{variavel.nome: valor})
    return interno(".my_name" if nome_do_agente else "=", calcular)


# =============================================================================================
# Entradas
# =============================================================================================
def ler_texto(texto, arquivo="<texto>"):
    """Lê um programa AgentSpeak de um texto. Devolve um Programa (use .instalar(agente))."""
    return Parser(separar_tokens(texto, arquivo), arquivo, texto).programa()


def ler_arquivo(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return ler_texto(arquivo.read(), str(caminho))


def ler_asl(caminho, nome=None, rastro=False):
    """Lê um agente de um arquivo .asl, como o pandas lê uma tabela com read_csv.

        robo = bdi.ler_asl("agentes/robo.asl")          # o nome do agente é "robo"
        casa.adicionar_agente(robo)

    O nome padrão é o do arquivo, sem a extensão. rastro=True mostra cada plano escolhido.
    """
    from .agente import Agente
    if nome is None:
        nome = os.path.splitext(os.path.basename(str(caminho)))[0]
    agente = Agente(nome)
    agente.mostrar_rastro = rastro
    ler_arquivo(caminho).instalar(agente)
    return agente


def ler_literal(texto):
    """'estoque(leite, 20)' -> Crenca("estoque", ["leite", 20]). Aceita variáveis: 'sujo(C)'."""
    parser = Parser(separar_tokens(texto, "<texto>"), "<texto>", texto)
    literal = parser.literal()
    if parser.atual().tipo != "fim":
        raise parser.erro("depois do literal não pode ter mais nada")
    fonte = "eu"
    if literal.fonte is not None:
        fonte = para_termo(literal.fonte, {})
    return Crenca(literal.nome, [para_termo(a, {}) for a in literal.argumentos], fonte)


def consultar(agente, pergunta):
    """Responde uma pergunta (um contexto em AgentSpeak) com as crenças, regras e condições."""
    parser = Parser(separar_tokens(pergunta, "<consulta>"), "<consulta>", pergunta)
    arvore = parser.contexto()
    if parser.atual().tipo != "fim":
        raise parser.erro("a pergunta terminou antes do fim")
    respostas = Resolvedor(agente).respostas(arvore, {})
    return [{nome: valor for nome, valor in r.items() if not nome.startswith("_")} for r in respostas]
