"""Construções de BDI da AgentDSL: regras (crenças deduzidas), fonte das crenças, consultar,
condição de manutenção (enquanto) e desistir — e a intercalação de intenções."""
import pytest

from agentdsl import ErroCompilacao, SistemaAgentes
from agentdsl.interpretador import PENDENTE, Simbolo
from agentdsl.semantica import Assinatura


class Ambiente:
    """Registra as ações; "demorar" fica pendente até alguém concluir (ou cancelar)."""

    def __init__(self):
        self.acoes, self.esperas = [], []

    def executar(self, ag, nome, args):
        self.acoes.append((ag.nome, nome, tuple(args)))
        if nome == "demorar":
            e = ag.esperar_acao()
            e.ao_cancelar = lambda: self.acoes.append((ag.nome, "cancelou", ()))
            self.esperas.append(e)
            return PENDENTE


def _acoes(*nomes):
    return {n: Assinatura((), "", variadica=True) for n in nomes}


def _sistema(fonte, *acoes, percepcoes=None):
    amb = Ambiente()
    sis = SistemaAgentes(fonte, ambiente=amb, acoes=_acoes(*acoes), percepcoes=percepcoes, intencoes=True)
    sis.iniciar()
    return sis, amb


def test_regra_deduz_crenca_e_vale_no_contexto_e_na_negacao():
    sis, amb = _sistema("""agente a {
        sorveteiro(b). sorveteiro(c). ocupado(c).
        disponivel(R) :- sorveteiro(R) & nao ocupado(R).
        todos_ocupados :- nao disponivel(_R).
        +!ver : disponivel(R) <- usar(R).
        +!ver2 : todos_ocupados <- esperar_um_pouco.
        +!ver2 <- ainda_tem.
    }""", "usar", "esperar_um_pouco", "ainda_tem")
    a = sis.encontrar("a")
    a.objetivo("ver")
    a.objetivo("ver2")
    sis.executar_ate_estabilizar()
    assert [x[1:] for x in amb.acoes] == [("usar", (sis.encontrar("a").deducoes()[0][1][0],)), ("ainda_tem", ())]
    assert ("disponivel", (a.deducoes()[0][1][0],)) in a.deducoes()
    # o atendente acredita que b ficou ocupado: ninguém disponível; a regra muda sozinha
    a.adicionar("ocupado", (amb.acoes[0][2][0],))
    a.objetivo("ver2")
    sis.executar_ate_estabilizar()
    assert amb.acoes[-1][1] == "esperar_um_pouco"


def test_regra_com_variavel_solta_na_cabeca_e_erro_e_regra_nao_gera_evento():
    with pytest.raises(ErroCompilacao) as e:
        SistemaAgentes("agente a { x(1). y(Z) :- x(_W). }")
    assert "'Z'" in str(e.value)
    sis = SistemaAgentes("agente a { x(1). y(Z) :- x(Z). +y(Z) <- verdadeiro. }")
    assert any("regras não geram eventos" in d.mensagem for d in sis.avisos)


def test_fonte_da_crenca_no_contexto_e_no_gatilho():
    sis, amb = _sistema("""agente a {
        +!avisar <- contar(b, pronto(1)); contar(b, pronto(2)).
    }
    agente b {
        +pronto(N)[fonte(a)] <- ouvi_de_a(N).
        +!quem : pronto(N)[fonte(F)] & N == 2 <- foi(F).
        +!quem2 : x(V)[fonte(eu)] <- meu(V).
        +!perc : p[fonte(percepcao)] <- vi.
        -pronto(N)[fonte(a)] <- a_desmentiu(N).
        -pronto(N)[fonte(eu)] <- esqueci(N).
        +!esquecer <- -pronto(2).
    }""", "ouvi_de_a", "foi", "meu", "vi", "a_desmentiu", "esqueci", percepcoes={("p", 0): ()})
    a, b = sis.encontrar("a"), sis.encontrar("b")
    a.objetivo("avisar")
    sis.executar_ate_estabilizar()
    b.adicionar("p")
    b.objetivo("quem")
    b.objetivo("perc")
    sis.executar_ate_estabilizar()
    assert [x[1:] for x in amb.acoes] == [("ouvi_de_a", (1,)), ("ouvi_de_a", (2,)), ("foi", (Simbolo("a"),)), ("vi", ())]
    assert b.fonte(("pronto", (1,))) == "a" and b.fonte(("p", ())) == "percepcao"
    # quem DESMENTE é a fonte do evento -b; quando ele mesmo tira, a fonte é eu
    sis2, amb2 = _sistema("""agente a { +!d <- desmentir(b, pronto(1)). }
    agente b { pronto(1). pronto(2).
        -pronto(N)[fonte(a)] <- a_desmentiu(N).
        -pronto(N)[fonte(eu)] <- esqueci(N).
        +!esquecer <- -pronto(2). }""", "a_desmentiu", "esqueci")
    sis2.encontrar("a").objetivo("d")
    sis2.encontrar("b").objetivo("esquecer")
    sis2.executar_ate_estabilizar()
    assert sorted(x[1:] for x in amb2.acoes) == [("a_desmentiu", (1,)), ("esqueci", (2,))]


def test_consultar_traz_as_respostas_com_a_fonte_de_quem_respondeu():
    sis, amb = _sistema("""agente a {
        +!perguntar <- consultar(b, anotado(_N)); consultar(b, livre_para(_R)); consultar(c, anotado(_M)).
        +anotado(N)[fonte(F)] <- soube(N, F).
        +livre_para(R) <- livre(R).
    }
    agente b {
        anotado(3). anotado(5). eu_sou(b).
        livre_para(R) :- eu_sou(R).
    }
    agente c { }""", "soube", "livre")
    a = sis.encontrar("a")
    a.objetivo("perguntar")
    sis.executar_ate_estabilizar()
    b = Simbolo("b")
    assert sorted(map(str, (x[1:] for x in amb.acoes))) == sorted(map(str, [("soube", (3, b)), ("soube", (5, b)),
                                                                          ("livre", (b,))]))
    assert any("não sabe" in l for l in a.log)            # c não tinha resposta


def test_contar_e_consultar_todos_sozinho_nao_falham():
    sis, amb = _sistema("agente a { +!g <- contar(todos, x); consultar(todos, y(_Y)); fim. }", "fim")
    sis.encontrar("a").objetivo("g")
    sis.executar_ate_estabilizar()
    assert amb.acoes[-1][1] == "fim"


def test_enquanto_reconsidera_quando_a_condicao_deixa_de_valer():
    sis, amb = _sistema("""agente r {
        +!fazer(N) enquanto esperando(N) <- demorar; pronto(N).
        -!fazer(N) <- larguei(N).
    }""", "demorar", "pronto", "larguei", percepcoes={("esperando", 1): ("num",)})
    r = sis.encontrar("r")
    r.adicionar("esperando", (1,))
    r.objetivo("fazer", (1,))
    sis.executar_ate_estabilizar()
    assert amb.acoes == [("r", "demorar", ())]
    r.remover("esperando", (1,))                  # o cliente foi embora no meio da ação
    sis.executar_ate_estabilizar()
    assert amb.acoes[1:] == [("r", "cancelou", ()), ("r", "larguei", (1,))]
    assert any("deixou de valer" in l for l in r.log) and not r.intencoes
    # plano que já terminou não é reconsiderado depois (a condição pode cair logo após a última ação)
    amb.acoes.clear()
    r.adicionar("esperando", (2,))
    r.objetivo("fazer", (2,))
    sis.executar_ate_estabilizar()
    amb.esperas[-1].concluir(True)
    sis.passo()
    r.remover("esperando", (2,))
    sis.executar_ate_estabilizar()
    assert [x[1] for x in amb.acoes] == ["demorar", "pronto"]


def test_desistir_larga_a_intencao_e_nao_a_que_nasce_depois():
    sis, amb = _sistema("""agente r {
        +pedido(N, S) <- !fazer(N).
        -pedido(N, _S) <- desistir(fazer(N)).
        +!fazer(N) : pedido(N, S) <- demorar; fiz(N, S).
    }""", "demorar", "fiz")
    r = sis.encontrar("r")
    r.adicionar("pedido", (1, "creme"))
    sis.executar_ate_estabilizar()
    # o pedido muda: -velho e +novo chegam juntos; só a intenção velha é largada
    r.remover("pedido", (1, "creme"))
    r.adicionar("pedido", (1, "chocolate"))
    sis.executar_ate_estabilizar()
    assert ("r", "cancelou", ()) in amb.acoes
    amb.esperas[-1].concluir(True)
    sis.executar_ate_estabilizar()
    assert amb.acoes[-1] == ("r", "fiz", (1, "chocolate"))
    with pytest.raises(ErroCompilacao) as e:
        SistemaAgentes("agente a { +x <- desistir(fazr). +!fazer <- verdadeiro. }")
    assert "quis dizer 'fazer'" in str(e.value)


def test_intencoes_de_fundo_so_avancam_acoes_mentais():
    """Enquanto a intenção da vez espera o corpo, um recado é tratado na hora (crenças e mensagens),
    mas uma ação do corpo ou um subobjetivo da outra intenção espera a vez."""
    sis, amb = _sistema("""agente r {
        +!trabalhar <- demorar; fim_trabalho.
        +recado <- +anotei; contar(s, ok); agir.
    }
    agente s { }""", "demorar", "fim_trabalho", "agir")
    r = sis.encontrar("r")
    r.objetivo("trabalhar")
    sis.executar_ate_estabilizar()
    r.adicionar("recado")
    sis.executar_ate_estabilizar()
    assert r.acredita("anotei") and sis.encontrar("s").acredita("ok")
    assert [x[1] for x in amb.acoes] == ["demorar"]          # agir espera a vez
    amb.esperas[-1].concluir(True)
    sis.executar_ate_estabilizar()
    assert [x[1] for x in amb.acoes] == ["demorar", "fim_trabalho", "agir"]
