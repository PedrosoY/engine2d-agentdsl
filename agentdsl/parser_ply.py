from __future__ import annotations
import re
import ply.lex as lex
import ply.yacc as yacc
from . import ast as A
from .erros import Diagnostico, ErroCompilacao, Posicao

# =============================================================================
# ANALISADOR LÉXICO
# =============================================================================

reservadas = {
    "agente": "AGENTE", "modelo": "MODELO", "sprite": "SPRITE", "em": "EM",
    "camada": "CAMADA", "nao": "NAO", "verdadeiro": "VERDADEIRO",
    "contar": "CONTAR", "pedir": "PEDIR", "desmentir": "DESMENTIR",
    "consultar": "CONSULTAR", "desistir": "DESISTIR", "enquanto": "ENQUANTO",
}

tokens = [
    "IDENT", "VAR", "NUM", "TEXTO",
    "SETA", "SE", "ABRE_COL", "FECHA_COL", "MENOS_MAIS", "MENOR_IGUAL", "MAIOR_IGUAL", "IGUAL", "DIFERENTE",
    "ABRE_CHAVE", "FECHA_CHAVE", "ABRE_PAR", "FECHA_PAR", "VIRGULA", "PONTO",
    "PONTO_VIRGULA", "DOIS_PONTOS", "E", "MAIS", "MENOS", "VEZES", "DIVIDIDO", "RESTO",
    "MENOR", "MAIOR", "EXCLAMACAO",
] + list(reservadas.values())

# Tokens simples: o PLY ordena as strings pelo tamanho da expressão (maior primeiro),
# então "<-" e "<=" são testados antes de "<" (princípio do maior lexema).
t_SETA = r"<-"
t_SE = r":-"
t_ABRE_COL = r"\["
t_FECHA_COL = r"\]"
t_MENOS_MAIS = r"-\+"
t_MENOR_IGUAL = r"<="
t_MAIOR_IGUAL = r">="
t_IGUAL = r"=="
t_DIFERENTE = r"!="
t_ABRE_CHAVE = r"\{"
t_FECHA_CHAVE = r"\}"
t_ABRE_PAR = r"\("
t_FECHA_PAR = r"\)"
t_VIRGULA = r","
t_PONTO = r"\."
t_PONTO_VIRGULA = r";"
t_DOIS_PONTOS = r":"
t_E = r"&"
t_MAIS = r"\+"
t_MENOS = r"-"
t_VEZES = r"\*"
t_DIVIDIDO = r"/"
t_RESTO = r"%"
t_MENOR = r"<"
t_MAIOR = r">"
t_EXCLAMACAO = r"!"

t_ignore = " \t\r"

ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}


def coluna(lexer, lexpos: int) -> int:
    """O PLY só guarda a posição absoluta (lexpos); a coluna é a distância até o último '\\n'."""
    inicio_linha = lexer.lexdata.rfind("\n", 0, lexpos) + 1
    return lexpos - inicio_linha + 1


def _pos(t, lexer=None) -> Posicao:
    # Só os tokens definidos por FUNÇÃO recebem t.lexer; os definidos por string não.
    lexer = lexer or getattr(t, "lexer", None) or _ultimo_lexer[0]
    return Posicao(t.lineno, coluna(lexer, t.lexpos))


def _erro_lexico(t, msg: str, pos: Posicao | None = None) -> None:
    t.lexer.erros.append(Diagnostico("lexico", msg, pos or _pos(t)))


# Tokens com ação: o PLY testa as FUNÇÕES na ordem em que aparecem no arquivo.
def t_COMENTARIO_BLOCO(t):
    r"/\*(.|\n)*?\*/"
    t.lexer.lineno += t.value.count("\n")


def t_COMENTARIO_BLOCO_ABERTO(t):
    r"/\*(.|\n)*"
    _erro_lexico(t, "comentário de bloco não fechado")
    t.lexer.lineno += t.value.count("\n")


def t_COMENTARIO_LINHA(t):
    r"//[^\n]*"


def t_newline(t):
    r"\n+"
    t.lexer.lineno += len(t.value)


def t_TEXTO(t):
    r'"([^"\\\n]|\\.)*"'
    partes, i, corpo = [], 0, t.value[1:-1]
    while i < len(corpo):
        c = corpo[i]
        if c == "\\":
            e = corpo[i + 1]
            if e in ESCAPES:
                partes.append(ESCAPES[e])
            else:
                _erro_lexico(t, f"sequência de escape inválida '\\{e}'",
                             Posicao(t.lineno, coluna(t.lexer, t.lexpos) + 2 + i))
            i += 2
        else:
            partes.append(c)
            i += 1
    valor = "".join(partes)
    t.value = (f'"{valor}"', valor)
    return t


def t_TEXTO_ABERTO(t):
    r'"([^"\\\n]|\\.)*'
    _erro_lexico(t, "texto não fechado (faltou \")")
    valor = t.value[1:]
    t.type = "TEXTO"
    t.value = (f'"{valor}"', valor)
    return t


def t_NUM_MALFORMADO(t):
    r"\d+(\.\d+)?[A-Za-z_][A-Za-z0-9_]*"
    _erro_lexico(t, f"número malformado {t.value!r}")
    num = re.match(r"\d+(\.\d+)?", t.value).group(0)
    t.type = "NUM"
    t.value = (num, float(num))
    return t


def t_NUM(t):
    r"\d+(\.\d+)?"
    t.value = (t.value, float(t.value) if "." in t.value else int(t.value))
    return t


def t_IDENT(t):
    r"[a-z][a-zA-Z0-9_]*"
    t.type = reservadas.get(t.value, "IDENT")
    return t


def t_VAR(t):
    r"[A-Z_][a-zA-Z0-9_]*"
    return t


def t_error(t):
    _erro_lexico(t, f"caractere inválido {t.value[0]!r}")
    t.lexer.skip(1)


def criar_lexer():
    lexer = lex.lex(debug=False, optimize=False)
    lexer.erros = []
    return lexer


def tokenizar(fonte: str) -> tuple[list[tuple[str, str, Posicao]], list[Diagnostico]]:
    """Lista (tipo, lexema, posição) — no mesmo formato da versão à mão, para comparar."""
    lexer = criar_lexer()
    lexer.input(_sem_bom(fonte))
    saida = []
    for t in lexer:
        lexema = t.value[0] if isinstance(t.value, tuple) else t.value
        saida.append((t.type, lexema, _pos(t, lexer)))
    return saida, lexer.erros


def _sem_bom(fonte: str) -> str:
    return fonte[1:] if fonte.startswith("﻿") else fonte


# =============================================================================
# ANALISADOR SINTÁTICO (LALR(1))
# Cada função p_* traz na docstring a regra da gramática que ela reduz.
# p[0] é o lado esquerdo; p[1], p[2], ... os símbolos do lado direito.
# =============================================================================

def pt(p, i: int) -> Posicao:
    """Posição do i-ésimo símbolo (terminal) da regra."""
    return Posicao(p.lineno(i), coluna(p.lexer, p.lexpos(i)))


def p_programa(p):
    """programa : agentes"""
    p[0] = A.Programa(p[1])


def p_agentes_vazio(p):
    """agentes : """
    p[0] = []


def p_agentes(p):
    """agentes : agentes agente"""
    p[0] = p[1] + [p[2]]


def p_agente(p):
    """agente : inicio IDENT pai sprite_opc ABRE_CHAVE itens FECHA_CHAVE"""
    tipo, pos = p[1]
    pai, pai_pos = p[3]
    ag = A.Agente(p[2], p[4], pos=pos, pai=pai, pai_pos=pai_pos, eh_modelo=tipo == "modelo")
    for item in p[6]:
        (ag.planos if isinstance(item, A.Plano) else ag.regras if isinstance(item, A.Regra)
         else ag.crencas).append(item)
    p[0] = ag


def p_inicio(p):
    """inicio : AGENTE
              | MODELO"""
    p[0] = (p[1], pt(p, 1))


def p_pai_vazio(p):
    """pai : """
    p[0] = (None, None)


def p_pai(p):
    """pai : DOIS_PONTOS IDENT"""
    p[0] = (p[2], pt(p, 2))


def p_sprite_opc(p):
    """sprite_opc :
                  | decl_sprite"""
    p[0] = p[1] if len(p) > 1 else None


def p_decl_sprite(p):
    """decl_sprite : SPRITE TEXTO em_opc camada_opc"""
    d = A.DeclSprite(p[2][1], pos=pt(p, 1))
    if p[3]:
        d.x, d.y = p[3]
    if p[4] is not None:
        d.camada = int(p[4])
    p[0] = d


def p_em_opc(p):
    """em_opc :
              | EM ABRE_PAR numero VIRGULA numero FECHA_PAR"""
    p[0] = (p[3], p[5]) if len(p) > 1 else None


def p_camada_opc(p):
    """camada_opc :
                  | CAMADA numero"""
    p[0] = p[2] if len(p) > 1 else None


def p_numero(p):
    """numero : NUM
              | MENOS NUM"""
    p[0] = p[1][1] if len(p) == 2 else -p[2][1]


def p_itens_vazio(p):
    """itens : """
    p[0] = []


def p_itens(p):
    """itens : itens item"""
    p[0] = p[1] + ([p[2]] if p[2] is not None else [])


def p_item(p):
    """item : crenca
            | regra
            | plano"""
    p[0] = p[1]


def p_item_erro(p):
    """item : error PONTO"""
    # Recuperação de erro: descarta tudo até o próximo '.' e segue com o próximo item.
    p[0] = None


def p_crenca(p):
    """crenca : literal PONTO"""
    p[0] = p[1]


def p_regra(p):
    """regra : literal SE contexto PONTO"""
    p[0] = A.Regra(p[1], p[3], p[1].pos)


def p_plano(p):
    """plano : sinal objetivo_opc literal fonte_opc contexto_opc manutencao_opc SETA corpo PONTO"""
    sinal, pos = p[1]
    p[0] = A.Plano(A.Evento(sinal, p[3], pos, objetivo=p[2], fonte=p[4]), p[5], p[8], pos=pos,
                   manutencao=p[6])


def p_manutencao_opc(p):
    """manutencao_opc :
                      | ENQUANTO contexto"""
    p[0] = p[2] if len(p) > 1 else []


def p_sinal(p):
    """sinal : MAIS
             | MENOS"""
    p[0] = (p[1], pt(p, 1))


def p_objetivo_opc(p):
    """objetivo_opc :
                    | EXCLAMACAO"""
    p[0] = len(p) > 1


def p_contexto_opc(p):
    """contexto_opc :
                    | DOIS_PONTOS contexto"""
    p[0] = p[2] if len(p) > 1 else []


def p_contexto(p):
    """contexto : condicao
                | contexto E condicao"""
    p[0] = [p[1]] if len(p) == 2 else p[1] + [p[3]]


def p_condicao_verdadeiro(p):
    """condicao : VERDADEIRO"""
    p[0] = A.Verdadeiro(pt(p, 1))


def p_condicao_nao(p):
    """condicao : NAO literal fonte_opc"""
    p[0] = A.CondLiteral(p[2], negado=True, pos=pt(p, 1), fonte=p[3])


def p_condicao_literal(p):
    """condicao : literal fonte_opc"""
    p[0] = A.CondLiteral(p[1], pos=p[1].pos, fonte=p[2])


def p_fonte_opc(p):
    """fonte_opc :
                 | ABRE_COL IDENT ABRE_PAR destino FECHA_PAR FECHA_COL"""
    if len(p) == 1:
        p[0] = None
        return
    if p[2] != "fonte":
        _ultimo_lexer[0].erros.append(Diagnostico("sintatico", f"anotação desconhecida '{p[2]}' (só existe "
                                                  "[fonte(F)])", pt(p, 2)))
    p[0] = p[4]


def p_condicao_comparacao(p):
    """condicao : arg relop arg"""
    # A posição da comparação é a do PRIMEIRO token dela (pode ser um '('), não a do nó
    # da esquerda: com tracking=True o PLY guarda onde cada não terminal começa (lexspan).
    inicio = Posicao(p.linespan(1)[0], coluna(p.lexer, p.lexspan(1)[0]))
    p[0] = A.Comparacao(p[2], p[1], p[3], inicio)


def p_relop(p):
    """relop : MENOR
             | MENOR_IGUAL
             | MAIOR
             | MAIOR_IGUAL
             | IGUAL
             | DIFERENTE"""
    p[0] = p[1]


def p_corpo(p):
    """corpo : acao
             | corpo PONTO_VIRGULA acao"""
    acoes = [p[1]] if len(p) == 2 else p[1] + [p[3]]
    p[0] = acoes


def p_acao_verdadeiro(p):
    """acao : VERDADEIRO"""
    p[0] = None


def p_acao_crenca(p):
    """acao : MAIS literal
            | MENOS literal
            | MENOS_MAIS literal"""
    p[0] = A.AcaoCrenca(p[1], p[2], pt(p, 1))


def p_acao_objetivo(p):
    """acao : EXCLAMACAO literal"""
    p[0] = A.AcaoObjetivo(p[2], pt(p, 1))


def p_acao_externa(p):
    """acao : literal"""
    p[0] = A.AcaoExterna(p[1].nome, p[1].args, p[1].pos)


def p_acao_comunicacao(p):
    """acao : ato ABRE_PAR destino VIRGULA literal FECHA_PAR"""
    ato, pos = p[1]
    p[0] = A.AcaoComunicacao(ato, p[3], p[5], pos)


def p_acao_desistir(p):
    """acao : DESISTIR ABRE_PAR literal FECHA_PAR"""
    p[0] = A.AcaoDesistir(p[3], pt(p, 1))


def p_ato(p):
    """ato : CONTAR
           | PEDIR
           | DESMENTIR
           | CONSULTAR"""
    p[0] = (p[1], pt(p, 1))


def p_destino_nome(p):
    """destino : IDENT"""
    p[0] = A.Atomo(p[1], pt(p, 1))


def p_destino_variavel(p):
    """destino : VAR"""
    p[0] = A.Variavel(p[1], pt(p, 1))


def p_literal(p):
    """literal : IDENT
               | IDENT ABRE_PAR FECHA_PAR
               | IDENT ABRE_PAR args FECHA_PAR"""
    p[0] = A.Literal(p[1], p[3] if len(p) == 5 else [], pt(p, 1))


def p_args(p):
    """args : arg
            | args VIRGULA arg"""
    p[0] = [p[1]] if len(p) == 2 else p[1] + [p[3]]


def p_arg_texto(p):
    """arg : TEXTO"""
    p[0] = A.Texto(p[1][1], pt(p, 1))


def p_arg_expr(p):
    """arg : expr"""
    p[0] = p[1]


def p_expr(p):
    """expr : termo
            | expr MAIS termo
            | expr MENOS termo"""
    p[0] = p[1] if len(p) == 2 else A.BinOp(p[2], p[1], p[3], pt(p, 2))


def p_termo(p):
    """termo : fator
             | termo VEZES fator
             | termo DIVIDIDO fator
             | termo RESTO fator"""
    p[0] = p[1] if len(p) == 2 else A.BinOp(p[2], p[1], p[3], pt(p, 2))


def p_fator_num(p):
    """fator : NUM"""
    p[0] = A.Numero(p[1][1], pt(p, 1))


def p_fator_var(p):
    """fator : VAR"""
    p[0] = A.Variavel(p[1], pt(p, 1))


def p_fator_atomo(p):
    """fator : IDENT"""
    p[0] = A.Atomo(p[1], pt(p, 1))


def p_fator_parenteses(p):
    """fator : ABRE_PAR expr FECHA_PAR"""
    p[0] = p[2]


def p_fator_negativo(p):
    """fator : MENOS fator"""
    f = p[2]
    p[0] = A.Numero(-f.valor, pt(p, 1)) if isinstance(f, A.Numero) else A.Negativo(f, pt(p, 1))


def p_error(t):
    if t is None:
        # Fim do arquivo no meio de uma regra: registra no fim do texto.
        lexer = _ultimo_lexer[0]
        dados = lexer.lexdata
        linha = dados.count("\n") + 1
        lexer.erros.append(Diagnostico("sintatico", "fim do arquivo inesperado",
                                       Posicao(linha, len(dados) - dados.rfind("\n"))))
        return
    lexema = t.value[0] if isinstance(t.value, tuple) else t.value
    _ultimo_lexer[0].erros.append(Diagnostico("sintatico", f"token inesperado {lexema!r}", _pos(t)))


_ultimo_lexer = [None]
_cache: dict = {}


class _Avisos:
    """Logger que guarda os avisos do gerador de tabelas (conflitos aparecem aqui)."""

    def __init__(self):
        self.mensagens: list[str] = []

    def warning(self, msg, *args, **kw):
        self.mensagens.append(msg % args)

    error = warning

    def info(self, *a, **k):
        pass

    debug = critical = info


def criar_parser():
    """Gera a tabela LALR(1) uma vez (sem gravar parsetab.py) e devolve (parser, avisos)."""
    if "parser" not in _cache:
        avisos = _Avisos()
        _cache["parser"] = yacc.yacc(start="programa", debug=False, write_tables=False,
                                     errorlog=avisos)
        _cache["avisos"] = avisos.mensagens
    return _cache["parser"], _cache["avisos"]


def analisar(fonte: str) -> tuple[A.Programa, list[Diagnostico]]:
    """Léxico + sintático com o PLY. Devolve a AST e os erros (mesma interface do parser.py)."""
    parser, _ = criar_parser()
    lexer = criar_lexer()
    _ultimo_lexer[0] = lexer
    prog = parser.parse(_sem_bom(fonte), lexer=lexer, tracking=True)
    if prog is None:
        prog = A.Programa()
    for ag in prog.agentes:
        for pl in ag.planos:
            pl.acoes = [a for a in pl.acoes if a is not None]
    return prog, lexer.erros


def analisar_ou_falhar(fonte: str) -> A.Programa:
    prog, erros = analisar(fonte)
    if erros:
        raise ErroCompilacao(erros)
    return prog


if __name__ == "__main__":
    import sys

    fonte = open(sys.argv[1], encoding="utf-8").read()
    toks, _ = tokenizar(fonte)
    for tipo, lexema, pos in toks:
        print(f"{str(pos):>7}  {tipo:<14} {lexema}")
    prog, erros = analisar(fonte)
    print()
    print(A.imprimir_arvore(prog))
    for e in erros:
        print(e.formatar(fonte, sys.argv[1]))
