"""Eventos, passos e planos.

Um plano no Jason:      +!produzir(S) : maquina_livre <- fazer_sorvete(S).
O mesmo plano aqui:     Plano("+!", Crenca("produzir", ["S"]), maquina_livre,
                              [fazer("fazer_sorvete", ["S"])])
"""

from .crencas import Crenca

# Os quatro tipos de evento (iguais aos do Jason)
ADICIONOU_CRENCA = "+"      # +b   : passou a acreditar em b
REMOVEU_CRENCA = "-"        # -b   : deixou de acreditar em b
NOVO_OBJETIVO = "+!"        # +!g  : quer alcançar g
OBJETIVO_FALHOU = "-!"      # -!g  : tentou alcançar g e falhou


class Evento:
    """Algo que aconteceu e pode disparar um plano: tipo ("+", "-", "+!", "-!") + literal."""

    def __init__(self, tipo, literal):
        self.tipo = tipo
        self.literal = literal

    def texto(self):
        return self.tipo + self.literal.texto()


class Passo:
    """Um item do corpo do plano. tipo: 'fazer', '+', '-', '!', 'desistir', 'contar' ou 'interno'."""

    def __init__(self, tipo, literal, destino="", funcao=None):
        self.tipo = tipo
        self.literal = literal
        self.destino = destino      # só usado em 'contar': o nome do agente que recebe
        self.funcao = funcao        # só usado em 'interno' (veja a função interno abaixo)


# Funções curtas para escrever o corpo do plano sem repetir Passo(...) toda hora.
def fazer(nome, argumentos=None):
    """Ação no ambiente (o seu Ambiente.executar decide o que acontece)."""
    return Passo("fazer", Crenca(nome, argumentos))


def crer(predicado, argumentos=None):
    """+b : adiciona uma crença."""
    return Passo("+", Crenca(predicado, argumentos))


def esquecer(predicado, argumentos=None):
    """-b : remove a primeira crença que encaixa (pode usar variáveis e '_')."""
    return Passo("-", Crenca(predicado, argumentos))


def alcancar(objetivo, argumentos=None):
    """!g : subobjetivo. O plano atual espera o plano de g terminar."""
    return Passo("!", Crenca(objetivo, argumentos))


def desistir(objetivo, argumentos=None):
    """.drop_intention(g) do Jason: larga as intenções que tentam alcançar g (aceita '_')."""
    return Passo("desistir", Crenca(objetivo, argumentos))


def contar_para(destino, predicado, argumentos=None):
    """.send(destino, tell, b) do Jason: o outro agente passa a acreditar em b (fonte = eu).

    Quem entrega é o Ambiente (Ambiente.entregar), então o destino pode ser o que o
    seu ambiente entender: o nome de um agente, ou "time" para falar com todos, etc.
    """
    return Passo("contar", Crenca(predicado, argumentos), destino)


def interno(nome, funcao):
    """Passo feito por uma função sua, sem gastar o ciclo (o leitor de .asl usa para
    .print, .send, X = expressão...). funcao(agente, ligacoes) devolve as ligações
    (pode acrescentar variáveis) ou None para dizer que falhou."""
    return Passo("interno", Crenca(nome), funcao=funcao)


def sempre(crencas, ligacoes):
    """Contexto que vale sempre (o plano sem ':' no Jason)."""
    return ligacoes


class Plano:
    """gatilho (tipo + literal) + contexto + corpo.

    contexto(crencas, ligacoes) recebe a BaseDeCrencas e as variáveis já ligadas
    pelo gatilho. Devolve as ligações (podendo acrescentar novas) se o plano
    serve agora, ou None se não serve.
    """

    def __init__(self, tipo, literal, contexto=sempre, corpo=None, fonte=None):
        self.gatilho = Evento(tipo, literal)
        self.contexto = contexto
        self.corpo = list(corpo or [])
        self.fonte = fonte          # +b[source(F)] do Jason: None aceita qualquer fonte
        self.numero = 0             # posição no agente (1, 2, 3...), só para o rastro
        self.texto_original = None  # como estava escrito no .asl (o leitor preenche)
        self.rotulo = None          # o @rotulo do .asl, se tinha

    def texto(self):
        """O plano como texto: o do .asl, ou um resumo para planos montados em Python."""
        if self.texto_original is not None:
            return self.texto_original
        gatilho = self.gatilho.texto()
        if self.fonte is not None:
            gatilho += "[source(" + str(self.fonte) + ")]"
        if self.contexto is not sempre:
            gatilho += " : " + getattr(self.contexto, "__name__", "contexto")
        passos = [descrever_passo(p) for p in self.corpo]
        return gatilho + (" <- " + "; ".join(passos) if passos else "") + "."

    def __repr__(self):
        return "<Plano " + str(self.numero) + ": " + self.texto() + ">"


def descrever_passo(passo):
    if passo.tipo == "fazer":
        return passo.literal.texto()
    if passo.tipo == "contar":
        return ".send(" + passo.destino + ", tell, " + passo.literal.texto() + ")"
    if passo.tipo == "desistir":
        return ".drop_intention(" + passo.literal.texto() + ")"
    if passo.tipo == "esquecer_todas":
        return ".abolish(" + passo.literal.texto() + ")"
    if passo.tipo == "interno":
        return passo.literal.texto()
    return passo.tipo + passo.literal.texto()


class Opcao:
    """Um plano aplicável e as ligações com que ele vai rodar."""

    def __init__(self, plano, ligacoes):
        self.plano = plano
        self.ligacoes = ligacoes
