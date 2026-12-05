"""A versão com PLY (agentdsl/parser_ply.py) tem que dar o MESMO resultado da versão à mão."""
import glob
import os

import pytest

pytest.importorskip("ply")

from agentdsl import lexer as LX, parser as P, parser_ply as Q  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARQUIVOS = sorted(a for a in glob.glob(os.path.join(RAIZ, "**", "*.agt"), recursive=True)
                  if "Library" not in a and "Saves" not in a)


def _ler(caminho):
    with open(caminho, encoding="utf-8") as f:
        return f.read()


def test_gramatica_lalr_sem_conflitos():
    _, avisos = Q.criar_parser()
    assert not [a for a in avisos if "conflict" in a.lower()], avisos


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: os.path.relpath(a, RAIZ))
def test_mesma_ast_e_mesmos_tokens(arquivo):
    fonte = _ler(arquivo)
    if "Solucoes" in arquivo:      # soluções das fases são só o corpo de um modelo
        fonte = "modelo robo {\n" + fonte + "\n}"
    toks_mao, _ = LX.tokenizar(fonte)
    toks_ply, _ = Q.tokenizar(fonte)
    assert [(t.tipo, t.lexema, t.pos) for t in toks_mao if t.tipo != "FIM"] == toks_ply
    ast_mao, erros_mao = P.analisar(fonte)
    ast_ply, erros_ply = Q.analisar(fonte)
    assert bool(erros_mao) == bool(erros_ply)   # exemplos/invalidos têm erro de propósito
    if erros_mao:
        return
    assert ast_mao == ast_ply      # mesmos nós, mesmos valores e mesmas posições linha:coluna


TRECHOS = [
    'agente a { +!g : x(1) & N >= 2 * (3 + -1) & nao y <- -+z(N % 2); !h; imprimir("oi\\n"). }',
    "modelo b : a sprite \"b.png\" em (-10, 2.5) camada 3 { vivo. +vida(V) : V < 0 <- verdadeiro. }",
    "agente c { +recado(pronto) : verdadeiro <- pegar; verdadeiro; entregar. -!g <- jogar_fora; !g. }",
    "agente e { +!g : vez(R) <- contar(R, pedido(N + 1, creme)); pedir(robo2, limpar); desmentir(todos, x). }",
    "/* comentário\n de bloco */ agente d { // linha\n  pos(1, 2). }",
    "agente f { disp(R) :- s(R) & nao o(R)[fonte(eu)]. +p(N)[fonte(F)] : q(N)[fonte(a)] enquanto r(N) "
    "<- desistir(g(N)); consultar(F, x(_Y)). +!g(_N) <- verdadeiro. }",
]


@pytest.mark.parametrize("fonte", TRECHOS)
def test_trechos_com_todas_as_construcoes(fonte):
    assert P.analisar(fonte) == Q.analisar(fonte)


@pytest.mark.parametrize("fonte", [
    "agente a { +g <- x }",              # faltou o ponto
    "agente a { +g x. }",                # faltou o <-
    "agente a { cren(1 }",               # parêntese sem fechar
    "agente { }",                        # faltou o nome
    "agente a { +g <- x. # }",           # caractere inválido
    'agente a { +g <- imprimir("sem fim). }',
])
def test_as_duas_versoes_acusam_os_mesmos_codigos_errados(fonte):
    _, erros_mao = P.analisar(fonte)
    _, erros_ply = Q.analisar(fonte)
    assert erros_mao and erros_ply
    # A fase do primeiro erro é a mesma; a mensagem da versão à mão é mais específica.
    assert erros_mao[0].fase == erros_ply[0].fase
