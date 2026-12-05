"""Crenças, unificação e a base de crenças.

Uma crença é um fato que o agente acredita, escrito como no Jason:
    estoque(leite, 20)      ->  Crenca("estoque", ["leite", 20])
    maquina_livre           ->  Crenca("maquina_livre")

Argumentos podem ser textos ("leite") ou números (20). Um texto que começa com
letra MAIÚSCULA ou com "_" é uma VARIÁVEL ("Q", "Sabor", "_"): ela serve para
perguntar "qual valor encaixa aqui?" na hora de consultar a base.
"""


def eh_variavel(termo):
    """'Q', 'Sabor' e '_' são variáveis; 'leite' e 20 não são."""
    if not isinstance(termo, str) or termo == "":
        return False
    return termo[0].isupper() or termo[0] == "_"


def formatar_termo(termo):
    """Mostra 20.0 como '20' (igual à versão em C++, que guarda números como double)."""
    if isinstance(termo, float) and termo.is_integer():
        return str(int(termo))
    return str(termo)


def termos_iguais(a, b):
    """Número só é igual a número e texto só a texto (20 != '20')."""
    a_eh_numero = isinstance(a, (int, float))
    b_eh_numero = isinstance(b, (int, float))
    if a_eh_numero != b_eh_numero:
        return False
    return a == b


class Crenca:
    """Predicado + argumentos. A fonte diz quem contou: 'eu', 'percepcao' ou o nome de um agente."""

    def __init__(self, predicado, argumentos=None, fonte="eu"):
        self.predicado = predicado
        self.argumentos = list(argumentos or [])
        self.fonte = fonte

    def texto(self):
        """estoque(leite, 20). A fonte não aparece: ela não faz parte do fato."""
        if not self.argumentos:
            return self.predicado
        return self.predicado + "(" + ", ".join(formatar_termo(a) for a in self.argumentos) + ")"

    def mesma_que(self, outra):
        """Mesmo fato (predicado e argumentos), seja quem for a fonte."""
        if self.predicado != outra.predicado or len(self.argumentos) != len(outra.argumentos):
            return False
        return all(termos_iguais(a, b) for a, b in zip(self.argumentos, outra.argumentos))

    def __repr__(self):
        return self.texto() if self.fonte == "eu" else self.texto() + "[source(" + self.fonte + ")]"

    def __str__(self):
        return self.texto()


def unificar(padrao, crenca, ligacoes):
    """Tenta encaixar o padrão (que pode ter variáveis) numa crença sem variáveis.

    Devolve as ligações aumentadas (ex.: {'Q': 20}) ou None se não encaixa.
    As ligações recebidas não são alteradas: trabalhamos numa cópia, assim quem
    chamou pode tentar outra crença com as ligações originais.
    """
    if padrao.predicado != crenca.predicado or len(padrao.argumentos) != len(crenca.argumentos):
        return None
    resultado = dict(ligacoes)
    for termo, valor in zip(padrao.argumentos, crenca.argumentos):
        if termo == "_":
            continue                                  # variável anônima: aceita qualquer coisa
        if eh_variavel(termo):
            if termo not in resultado:
                resultado[termo] = valor              # primeira vez: a variável ganha o valor
            elif not termos_iguais(resultado[termo], valor):
                return None                           # já tinha outro valor: não encaixa
        elif not termos_iguais(termo, valor):
            return None
    return resultado


def substituir(literal, ligacoes):
    """Troca as variáveis pelos valores ligados: produzir(S) com {'S': 'morango'} -> produzir(morango)."""
    novos = [ligacoes.get(a, a) if eh_variavel(a) else a for a in literal.argumentos]
    return Crenca(literal.predicado, novos, literal.fonte)


class BaseDeCrencas:
    """Lista de crenças do agente, na ordem em que foram adicionadas."""

    def __init__(self):
        self._crencas = []

    def adicionar(self, crenca):
        """Devolve True se a crença é nova (só então o agente gera o evento +crença)."""
        if self.contem(crenca):
            return False
        self._crencas.append(crenca)
        return True

    def remover(self, padrao):
        """Remove a primeira crença que encaixa no padrão e a devolve (None se não havia)."""
        crenca = self.buscar(padrao)
        if crenca is not None:
            self._crencas.remove(crenca)
        return crenca

    def contem(self, crenca):
        return any(c.mesma_que(crenca) for c in self._crencas)

    def buscar(self, padrao, ligacoes=None):
        """A primeira crença guardada que encaixa no padrão (com a fonte), ou None."""
        for crenca in self._crencas:
            if unificar(padrao, crenca, ligacoes or {}) is not None:
                return crenca
        return None

    def consultar(self, padrao, ligacoes=None):
        """Todas as respostas: uma lista de ligações, uma para cada crença que encaixa."""
        respostas = []
        for crenca in self._crencas:
            resultado = unificar(padrao, crenca, ligacoes or {})
            if resultado is not None:
                respostas.append(resultado)
        return respostas

    def consultar_primeiro(self, padrao, ligacoes=None):
        """Só a primeira resposta (o caso mais comum dentro de um contexto), ou None."""
        respostas = self.consultar(padrao, ligacoes)
        return respostas[0] if respostas else None

    def todas(self):
        return list(self._crencas)

    def tamanho(self):
        return len(self._crencas)

    # Para usar como uma lista: for c in agente.crencas, len(agente.crencas), print(agente.crencas)
    def __iter__(self):
        return iter(list(self._crencas))

    def __len__(self):
        return len(self._crencas)

    def __repr__(self):
        return "[" + ", ".join(repr(c) for c in self._crencas) + "]"
