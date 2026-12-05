"""Comunicação entre agentes: contar / desmentir / pedir mexem na mente de OUTRO agente."""
import pytest

from agentdsl import ErroCompilacao, SistemaAgentes
from agentdsl.interpretador import Simbolo
from agentdsl.parser import analisar

DUPLA = """
agente atendente {
    vez(sorveteiro).
    +!atender : vez(R) <- contar(R, pedido(7, creme)).
    +pronto(N) <- -pronto(N); imprimir("entreguei", N).
}
agente sorveteiro {
    +pedido(N, S) <- -pedido(N, S); imprimir("fiz", S); contar(atendente, pronto(N)).
}
"""


@pytest.mark.parametrize("intencoes", [False, True])
def test_contar_vira_crenca_e_evento_no_outro_agente(intencoes):
    s = SistemaAgentes(DUPLA, intencoes=intencoes)
    s.iniciar()
    s.agentes["atendente"].objetivo("atender")
    s.executar_ate_estabilizar()
    prints = [l for l in s.log if "fiz" in l or "entreguei" in l]
    assert prints == ["[sorveteiro] fiz creme", "[atendente] entreguei 7"]
    assert s.stats["mensagens"] == 2
    # cada um apagou o recado depois de ler
    assert not s.agentes["sorveteiro"].crencas
    assert s.agentes["atendente"].crencas == {("vez", (Simbolo("sorveteiro"),))}


def test_origem_da_crenca_fica_guardada():
    s = SistemaAgentes("agente a { +!ir <- contar(b, oi(1)). } agente b { +oi(_N) <- verdadeiro. }")
    s.iniciar()
    s.agentes["a"].objetivo("ir")
    s.executar_ate_estabilizar()
    b = s.agentes["b"]
    assert b.acredita("oi", 1)
    assert b.origens == {("oi", (1,)): "a"}
    b.remover("oi", (1,))
    assert b.origens == {}


def test_pedir_da_um_objetivo_e_desmentir_remove():
    fonte = """
    agente chefe { +!ir <- pedir(ajudante, limpar(2)); contar(ajudante, sujo); desmentir(ajudante, sujo). }
    agente ajudante {
        +!limpar(N) <- imprimir("limpando", N).
        +sujo <- imprimir("sujou").
        -sujo <- imprimir("limpou").
    }"""
    s = SistemaAgentes(fonte, intencoes=True)
    s.iniciar()
    s.agentes["chefe"].objetivo("ir")
    s.executar_ate_estabilizar()
    assert [l for l in s.log if l.startswith("[ajudante]") and "->" not in l] == \
        ["[ajudante] limpando 2", "[ajudante] sujou", "[ajudante] limpou"]


def test_contar_para_todos_e_destino_em_variavel():
    fonte = """
    agente a { quem(c). +!ir : quem(Q) <- contar(todos, oi); contar(Q, so_para_c). }
    agente b { +oi <- verdadeiro. }
    agente c { +oi <- verdadeiro. +so_para_c <- verdadeiro. }"""
    s = SistemaAgentes(fonte)
    s.iniciar()
    s.agentes["a"].objetivo("ir")
    s.executar_ate_estabilizar()
    assert s.agentes["b"].crencas == {("oi", ())}
    assert s.agentes["c"].crencas == {("oi", ()), ("so_para_c", ())}
    assert not s.agentes["a"].acredita("oi")          # todos = todos os OUTROS


def test_destino_que_nao_existe_faz_o_objetivo_falhar():
    fonte = """
    agente a { quem(fantasma). +!ir : quem(Q) <- contar(Q, oi). -!ir <- imprimir("ninguém ouviu"). }"""
    s = SistemaAgentes(fonte, intencoes=True, alvos=("fantasma",))
    s.iniciar()
    s.agentes["a"].objetivo("ir")
    s.executar_ate_estabilizar()
    assert any("não existe" in l for l in s.log)
    assert any("ninguém ouviu" in l for l in s.log)


def test_instancias_de_modelo_sao_encontradas_pelo_nome():
    s = SistemaAgentes("modelo robo { +!ir <- contar(robo_b, oi). +oi <- verdadeiro. }")
    a, b = s.criar_instancia("robo", "robo_a"), s.criar_instancia("robo", "robo_b")
    a.objetivo("ir")
    s.executar_ate_estabilizar()
    assert b.acredita("oi") and not a.acredita("oi")
    assert s.encontrar("robo_b") is b


def test_evento_contado_por_outro_nao_gera_aviso_de_evento_que_nunca_acontece():
    s = SistemaAgentes(DUPLA)
    assert not [d for d in s.avisos if "nunca será gerado" in d.mensagem]


@pytest.mark.parametrize("fonte, trecho", [
    ("agente a { +!x <- pedir(b, voar). } agente b { +!correr <- verdadeiro. }", "nenhum agente tem um plano '+!voar'"),
    ("agente a { +!x <- contar(Z, oi). }", "variável 'Z'"),
    ("agente a { +!x <- contar(b, oi(N)). } agente b { +oi(_X) <- verdadeiro. }", "variável 'N'"),
])
def test_erros_semanticos_da_comunicacao(fonte, trecho):
    with pytest.raises(ErroCompilacao) as e:
        SistemaAgentes(fonte)
    assert trecho in str(e.value)


def test_destino_desconhecido_e_aviso_e_erro_de_sintaxe_tem_mensagem_clara():
    s = SistemaAgentes("agente a { +!x <- contar(bb, oi). } agente b { +oi <- verdadeiro. }")
    assert any("'bb' em 'contar' não é um agente declarado" in d.mensagem for d in s.avisos)
    _, erros = analisar("agente a { +!x <- contar(10, oi). }")
    assert "esperava o nome do agente que vai receber" in erros[0].mensagem


def test_valores_atomicos_viajam_como_simbolos():
    s = SistemaAgentes("agente a { +!x <- contar(b, sabor(chocolate)). } agente b { +sabor(_S) <- verdadeiro. }")
    s.iniciar()
    s.agentes["a"].objetivo("x")
    s.executar_ate_estabilizar()
    assert s.agentes["b"].crencas == {("sabor", (Simbolo("chocolate"),))}
