"""Testes do leitor de AgentSpeak (.asl). Os mesmos casos estão em cpp/testes/testes.cpp."""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import bdi  # noqa: E402
from bdi import Agente, Ambiente, ErroASL, ler_literal, ler_texto  # noqa: E402

LOJA_ASL = """
carteira(500).
preco(pao, 7).
preco(leite, 5).
pode_pagar(P) :- preco(P, V) & carteira(D) & D >= V.

+!comprar(P) : pode_pagar(P) & preco(P, V) & aberta
    <- pagar(V); -+carteira(500 - V); .send(caixa, achieve, registrar(P)).
+!comprar(P) <- +sem_dinheiro(P).
"""

CAIXA_ASL = """
+!registrar(P)[source(A)] <- .my_name(N); +vendido(P, A, N).
+aviso[source(gerente)] <- +ouviu_o_gerente.
"""


class Loja(Ambiente):
    """Ações pagar e quebrar; condição aberta."""

    def __init__(self):
        super().__init__()
        self.pagos = []
        self.esta_aberta = True

    def pagar(self, agente, valor):
        self.pagos.append(valor)

    def quebrar(self, agente):
        return False                      # sempre falha

    def aberta(self, agente):
        return self.esta_aberta


def loja_com(texto_cliente, texto_caixa=CAIXA_ASL):
    loja = Loja()
    cliente = Agente("cliente")
    ler_texto(texto_cliente, "cliente.asl").instalar(cliente)
    caixa = Agente("caixa")
    ler_texto(texto_caixa, "caixa.asl").instalar(caixa)
    loja.adicionar_agente(cliente)
    loja.adicionar_agente(caixa)
    return loja, cliente, caixa


def test_ler_literal_le_numeros_textos_e_variaveis():
    literal = ler_literal("estoque(leite, 20, Q)")
    assert literal.predicado == "estoque"
    assert literal.argumentos == ["leite", 20, "Q"]


def test_crencas_regras_e_planos_iniciais():
    _, cliente, _ = loja_com(LOJA_ASL)
    assert [c.texto() for c in cliente.listar_crencas()] == ["carteira(500)", "preco(pao, 7)", "preco(leite, 5)"]
    assert cliente.valor("carteira") == 500
    assert cliente.valor("preco", 1) == 7
    assert cliente.valor("nao_existe") is None
    assert len(cliente.listar_planos()) == 2


def test_consultar_devolve_todas_as_respostas():
    _, cliente, _ = loja_com(LOJA_ASL)
    assert cliente.consultar("preco(X, V) & V > 5") == [{"X": "pao", "V": 7}]
    assert cliente.consultar("preco(X, _)") == [{"X": "pao"}, {"X": "leite"}]
    assert cliente.consultar("preco(arroz, _)") == []


def test_regra_vale_no_contexto_e_na_consulta():
    _, cliente, _ = loja_com(LOJA_ASL)
    assert cliente.acredita("pode_pagar(pao)")
    cliente.crer("carteira(3)")
    cliente.esquecer("carteira(500)")
    assert not cliente.acredita("pode_pagar(pao)")


def test_plano_usa_regra_condicao_conta_e_mensagem():
    loja, cliente, caixa = loja_com(LOJA_ASL)
    cliente.dar_objetivo("comprar(pao)")
    loja.rodar(20)
    assert loja.pagos == [7]
    assert cliente.valor("carteira") == 493                   # -+carteira(500 - V)
    assert caixa.acredita("vendido(pao, cliente, caixa)")      # source(A) e .my_name(N)


def test_condicao_do_ambiente_decide_o_plano():
    loja, cliente, _ = loja_com(LOJA_ASL)
    loja.esta_aberta = False
    cliente.dar_objetivo("comprar(pao)")
    loja.rodar(20)
    assert loja.pagos == []
    assert cliente.acredita("sem_dinheiro(pao)")


def test_gatilho_com_fonte_so_aceita_aquela_fonte():
    loja, cliente, caixa = loja_com(LOJA_ASL)
    cliente.contar("caixa", "aviso")
    loja.rodar(5)
    assert not caixa.acredita("ouviu_o_gerente")


def test_acao_que_devolve_false_dispara_o_plano_de_falha():
    loja, cliente, _ = loja_com("!tentar.\n+!tentar <- quebrar.\n-!tentar <- +desisti.\n")
    loja.rodar(10)
    assert cliente.acredita("desisti")


def test_objetivo_inicial_aparece_em_listar_objetivos():
    _, cliente, _ = loja_com("!comprar(pao).\n" + LOJA_ASL)
    assert [o.texto() for o in cliente.listar_objetivos()] == ["comprar(pao)"]


def test_erro_de_sintaxe_diz_arquivo_e_linha():
    with pytest.raises(ErroASL, match=r"ruim\.asl:2"):
        ler_texto("ok.\n+!a <- b(.\n", "ruim.asl")


def test_acao_que_o_ambiente_nao_tem_e_avisada_ao_adicionar():
    agente = Agente("z")
    ler_texto("+!a <- voar(1).", "voar.asl").instalar(agente)
    with pytest.raises(ErroASL, match=r"voar\.asl:1.*voar"):
        Loja().adicionar_agente(agente)


def test_acao_com_argumentos_errados_e_avisada_ao_adicionar():
    agente = Agente("z")
    ler_texto("+!a <- pagar.", "pagar.asl").instalar(agente)
    with pytest.raises(ErroASL, match=r"pagar\.asl:1"):
        Loja().adicionar_agente(agente)


def test_ler_asl_usa_o_nome_do_arquivo():
    pasta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "agentes")
    robo = bdi.ler_asl(os.path.join(pasta, "robo.asl"))
    assert robo.nome == "robo"
    assert [o.texto() for o in robo.listar_objetivos()] == ["limpar_casa"]


# ----- montar o agente pelo código (sem arquivo .asl) ---------------------------------------

def robo_pelo_codigo():
    robo = Agente("robo")
    robo.crer("carteira(500)")
    robo.adicionar_regra("rico :- carteira(D) & D > 100.")
    robo.adicionar_plano("+!comprar(P) : rico <- pagar(7); +comprou(P).")
    robo.adicionar_plano("+!comprar(P) <- +sem_dinheiro(P).")
    robo.dar_objetivo("comprar(pao)")
    return robo


def test_agente_montado_pelo_codigo_roda_igual():
    loja = Loja()
    robo = robo_pelo_codigo()
    loja.adicionar_agente(robo)
    loja.rodar(10)
    assert loja.pagos == [7]
    assert robo.acredita("comprou(pao)")


def test_adicionar_asl_aceita_varias_linhas():
    robo = Agente("robo").adicionar_asl("""
        carteira(500).
        rico :- carteira(D) & D > 100.
        +!comprar(P) : rico <- +comprou(P).
    """)
    assert robo.acredita("rico")
    assert len(robo.listar_planos()) == 1


def test_adicionar_plano_recusa_mais_de_uma_coisa():
    with pytest.raises(ErroASL, match="adicionar_plano"):
        Agente("z").adicionar_plano("a. +!x <- y.")


def test_acao_de_plano_do_codigo_tambem_e_conferida():
    agente = Agente("z")
    agente.adicionar_plano("+!a <- voar.")
    with pytest.raises(ErroASL, match="voar"):
        Loja().adicionar_agente(agente)


def test_salvar_asl_e_ler_de_volta(tmp_path):
    robo = robo_pelo_codigo()
    caminho = robo.salvar_asl(str(tmp_path / "robo.asl"))
    lido = bdi.ler_asl(caminho)
    assert lido.listar_planos() == robo.listar_planos()
    assert [c.texto() for c in lido.listar_crencas()] == ["carteira(500)"]
    assert [o.texto() for o in lido.listar_objetivos()] == ["comprar(pao)"]
    assert lido.acredita("rico")


# ----- tirar crenças, planos e regras ------------------------------------------------------

def test_esquecer_tira_uma_e_esquecer_todas_tira_todas():
    agente = Agente("a").adicionar_asl("sujo(sala). sujo(quarto). sujo(cozinha).")
    assert agente.esquecer("sujo(_)")
    assert len(agente.consultar("sujo(C)")) == 2
    assert agente.esquecer_todas("sujo(_)") == 2
    assert not agente.acredita("sujo(_)")


def test_abolish_no_asl_tira_todas():
    loja, cliente, _ = loja_com("x(1). x(2). x(3).\n!limpar.\n+!limpar <- .abolish(x(_)); +limpo.\n")
    loja.rodar(5)
    assert cliente.acredita("limpo") and not cliente.acredita("x(_)")


def test_remover_plano_por_numero_rotulo_gatilho_e_texto():
    agente = Agente("a").adicionar_asl("""
        @primeiro +!g <- +um.
        +!g : x <- +dois.
        +!h <- +tres.
        +b <- +quatro.
    """)
    assert agente.remover_plano("primeiro") == 1                      # pelo rótulo
    assert agente.remover_plano("+!g : x <- +dois.") == 1              # pelo texto
    assert agente.remover_plano(2) == 1                                # pelo número (+b)
    assert agente.listar_planos() == ["+!h <- +tres."]
    assert agente.remover_plano("+!h") == 1                            # pelo gatilho
    assert agente.remover_plano("+!nao_existe") == 0
    assert agente.listar_planos() == []


def test_plano_removido_nao_e_mais_escolhido():
    loja, cliente, _ = loja_com("+!comprar(P) <- pagar(1).\n+!comprar(P) <- pagar(2).\n")
    cliente.remover_plano(1)
    cliente.dar_objetivo("comprar(pao)")
    loja.rodar(5)
    assert loja.pagos == [2]


def test_remover_regra():
    agente = Agente("a").adicionar_asl("saldo(500). rico :- saldo(S) & S > 100.")
    assert agente.acredita("rico")
    assert agente.remover_regra("rico") == 1
    assert not agente.acredita("rico")
