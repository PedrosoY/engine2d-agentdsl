"""Testes da biblioteca BDI. Os mesmos casos estão em cpp/testes/testes.cpp."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from bdi import (Agente, Ambiente, BaseDeCrencas, Crenca, Evento, Plano, alcancar,  # noqa: E402
                 contar_para, crer, desistir, esquecer, fazer, sempre, unificar)


class AmbienteDeTeste(Ambiente):
    """Guarda as ações feitas; as ações em 'falhas' devolvem False."""

    def __init__(self):
        super().__init__()
        self.percepcoes = []
        self.feitas = []
        self.falhas = []

    def perceber(self, agente):
        return self.percepcoes

    def executar(self, agente, acao):
        self.feitas.append(acao.texto())
        return acao.texto() not in self.falhas


def agente_no_ambiente(nome="ag"):
    ambiente = AmbienteDeTeste()
    agente = Agente(nome)
    ambiente.adicionar_agente(agente)
    return agente, ambiente


def tipos_dos_eventos(agente):
    return [e.texto() for e in agente.eventos]


# ----- unificação --------------------------------------------------------------------------
def test_unificar_liga_variaveis():
    lig = unificar(Crenca("estoque", ["leite", "Q"]), Crenca("estoque", ["leite", 20]), {})
    assert lig == {"Q": 20}


def test_unificar_falha_com_predicado_ou_valor_diferente():
    assert unificar(Crenca("estoque", ["leite"]), Crenca("preco", ["leite"]), {}) is None
    assert unificar(Crenca("estoque", ["leite"]), Crenca("estoque", ["ovo"]), {}) is None
    assert unificar(Crenca("estoque", ["leite"]), Crenca("estoque", ["leite", 1]), {}) is None


def test_unificar_respeita_ligacao_existente():
    assert unificar(Crenca("par", ["X", "X"]), Crenca("par", [1, 1]), {}) == {"X": 1}
    assert unificar(Crenca("par", ["X", "X"]), Crenca("par", [1, 2]), {}) is None
    assert unificar(Crenca("p", ["X"]), Crenca("p", [5]), {"X": 4}) is None


def test_variavel_anonima_aceita_tudo_e_nao_liga():
    assert unificar(Crenca("par", ["_", "_"]), Crenca("par", [1, 2]), {}) == {}


# ----- base de crenças ----------------------------------------------------------------------
def test_base_nao_repete_crenca():
    base = BaseDeCrencas()
    assert base.adicionar(Crenca("maquina_livre"))
    assert not base.adicionar(Crenca("maquina_livre"))
    assert base.tamanho() == 1


def test_base_consulta_varias_respostas():
    base = BaseDeCrencas()
    base.adicionar(Crenca("estoque", ["leite", 20]))
    base.adicionar(Crenca("estoque", ["ovo", 6]))
    respostas = base.consultar(Crenca("estoque", ["Item", "Q"]))
    assert respostas == [{"Item": "leite", "Q": 20}, {"Item": "ovo", "Q": 6}]
    assert base.consultar_primeiro(Crenca("estoque", ["ovo", "Q"])) == {"Q": 6}
    assert base.consultar_primeiro(Crenca("estoque", ["sal", "Q"])) is None


def test_base_remove_por_padrao():
    base = BaseDeCrencas()
    base.adicionar(Crenca("estoque", ["leite", 20]))
    removida = base.remover(Crenca("estoque", ["leite", "_"]))
    assert removida.texto() == "estoque(leite, 20)"
    assert base.tamanho() == 0
    assert base.remover(Crenca("estoque", ["leite", "_"])) is None


# ----- eventos ------------------------------------------------------------------------------
def test_mudar_crencas_gera_eventos():
    agente = Agente("ag")
    agente.adicionar_crenca(Crenca("maquina_livre"))
    agente.adicionar_crenca(Crenca("maquina_livre"))         # repetida: sem evento
    agente.remover_crenca(Crenca("maquina_livre"))
    agente.remover_crenca(Crenca("maquina_livre"))           # já não existe: sem evento
    agente.adicionar_objetivo(Crenca("produzir"))
    assert tipos_dos_eventos(agente) == ["+maquina_livre", "-maquina_livre", "+!produzir"]


# ----- planos -------------------------------------------------------------------------------
def test_escolhe_o_primeiro_plano_cujo_contexto_vale():
    agente, ambiente = agente_no_ambiente()

    def ocupada(crencas, lig):
        return crencas.consultar_primeiro(Crenca("maquina_ocupada"), lig)

    def livre(crencas, lig):
        return crencas.consultar_primeiro(Crenca("maquina_livre"), lig)

    agente.adicionar_plano(Plano("+!", Crenca("produzir", ["S"]), ocupada, [fazer("esperar")]))
    agente.adicionar_plano(Plano("+!", Crenca("produzir", ["S"]), livre, [fazer("bater", ["S"])]))
    agente.adicionar_plano(Plano("+!", Crenca("produzir", ["S"]), sempre, [fazer("desistir")]))
    agente.crencas.adicionar(Crenca("maquina_livre"))

    opcoes = agente.planos_aplicaveis(Evento("+!", Crenca("produzir", ["morango"])))
    assert [o.plano.numero for o in opcoes] == [2, 3]
    assert opcoes[0].ligacoes == {"S": "morango"}

    agente.adicionar_objetivo(Crenca("produzir", ["morango"]))
    ambiente.rodar()
    assert ambiente.feitas == ["bater(morango)"]


def test_contexto_pode_ligar_novas_variaveis():
    agente, ambiente = agente_no_ambiente()

    def tem_leite(crencas, lig):
        return crencas.consultar_primeiro(Crenca("estoque", ["leite", "Q"]), lig)

    agente.adicionar_plano(Plano("+!", Crenca("mostrar"), tem_leite, [fazer("dizer", ["Q"])]))
    agente.crencas.adicionar(Crenca("estoque", ["leite", 20]))
    agente.adicionar_objetivo(Crenca("mostrar"))
    ambiente.rodar()
    assert ambiente.feitas == ["dizer(20)"]


def test_so_acao_no_ambiente_gasta_o_ciclo():
    agente, ambiente = agente_no_ambiente()
    agente.adicionar_plano(Plano("+!", Crenca("g"), sempre, [
        fazer("a"), crer("feito", ["a"]), esquecer("feito", ["_"]), fazer("b"), crer("fim")]))
    agente.adicionar_objetivo(Crenca("g"))
    agente.ciclo()                       # trata +!g e anda até a 1ª ação
    assert ambiente.feitas == ["a"]
    agente.ciclo()                       # crer e esquecer não gastam o ciclo: já faz b
    assert ambiente.feitas == ["a", "b"]
    assert not agente.crencas.contem(Crenca("feito", ["a"]))
    assert not agente.crencas.contem(Crenca("fim"))
    agente.ciclo()
    assert agente.crencas.contem(Crenca("fim"))


def test_todos_os_eventos_do_ciclo_sao_tratados():
    agente, ambiente = agente_no_ambiente()
    agente.adicionar_plano(Plano("+", Crenca("viu", ["X"]), sempre, [fazer("olhar", ["X"])]))
    for n in [1, 2, 3]:
        agente.adicionar_crenca(Crenca("viu", [n]))
    agente.ciclo()
    assert len(agente.eventos) == 0      # os 3 eventos viraram 3 intenções...
    assert len(agente.intencoes) == 3
    assert ambiente.feitas == ["olhar(1)"]   # ...mas só uma ação por ciclo
    ambiente.rodar()
    assert ambiente.feitas == ["olhar(1)", "olhar(2)", "olhar(3)"]


def test_subobjetivo_empilha_na_mesma_intencao():
    agente, ambiente = agente_no_ambiente()
    agente.adicionar_plano(Plano("+!", Crenca("principal"), sempre, [
        fazer("antes"), alcancar("sub", [7]), fazer("depois")]))
    agente.adicionar_plano(Plano("+!", Crenca("sub", ["N"]), sempre, [fazer("dentro", ["N"])]))
    agente.adicionar_objetivo(Crenca("principal"))
    ambiente.rodar()
    assert ambiente.feitas == ["antes", "dentro(7)", "depois"]


def test_intencoes_intercaladas_round_robin():
    agente, ambiente = agente_no_ambiente()
    agente.adicionar_plano(Plano("+!", Crenca("a"), sempre, [fazer("a1"), fazer("a2"), fazer("a3")]))
    agente.adicionar_plano(Plano("+!", Crenca("b"), sempre, [fazer("b1"), fazer("b2"), fazer("b3")]))
    agente.adicionar_objetivo(Crenca("a"))
    agente.adicionar_objetivo(Crenca("b"))
    ambiente.rodar()
    assert ambiente.feitas == ["a1", "b1", "a2", "b2", "a3", "b3"]


# ----- falhas -------------------------------------------------------------------------------
def test_falha_de_acao_dispara_menos_objetivo():
    agente, ambiente = agente_no_ambiente()
    ambiente.falhas = ["quebrar"]
    agente.adicionar_plano(Plano("+!", Crenca("g"), sempre, [fazer("quebrar"), fazer("nunca")]))
    agente.adicionar_plano(Plano("-!", Crenca("g"), sempre, [fazer("consertar")]))
    agente.adicionar_objetivo(Crenca("g"))
    ambiente.rodar()
    assert ambiente.feitas == ["quebrar", "consertar"]


def test_objetivo_sem_plano_dispara_menos_objetivo():
    agente, ambiente = agente_no_ambiente()
    agente.adicionar_plano(Plano("-!", Crenca("g", ["X"]), sempre, [fazer("desculpa", ["X"])]))
    agente.adicionar_objetivo(Crenca("g", [1]))
    ambiente.rodar()
    assert ambiente.feitas == ["desculpa(1)"]


def test_falha_sem_tratador_abandona_a_intencao():
    agente, ambiente = agente_no_ambiente()
    ambiente.falhas = ["quebrar"]
    agente.adicionar_plano(Plano("+!", Crenca("g"), sempre, [fazer("quebrar"), fazer("nunca")]))
    agente.adicionar_objetivo(Crenca("g"))
    ambiente.rodar()
    assert ambiente.feitas == ["quebrar"]
    assert agente.intencoes == []


def test_falha_sobe_para_o_objetivo_pai():
    agente, ambiente = agente_no_ambiente()
    ambiente.falhas = ["quebrar"]
    agente.adicionar_plano(Plano("+!", Crenca("pai"), sempre, [alcancar("filho"), fazer("nunca")]))
    agente.adicionar_plano(Plano("+!", Crenca("filho"), sempre, [fazer("quebrar")]))
    agente.adicionar_plano(Plano("-!", Crenca("pai"), sempre, [fazer("plano_b")]))
    agente.adicionar_objetivo(Crenca("pai"))
    ambiente.rodar()
    assert ambiente.feitas == ["quebrar", "plano_b"]


def test_laco_que_repete_o_objetivo_nao_cresce_a_pilha():
    agente, ambiente = agente_no_ambiente()
    agente.adicionar_plano(Plano("+!", Crenca("andar"), sempre, [fazer("passo"), alcancar("andar")]))
    agente.adicionar_objetivo(Crenca("andar"))
    for _ in range(50):
        agente.ciclo()
    assert len(ambiente.feitas) == 50
    assert len(agente.intencoes[0].quadros) == 1


def test_laco_so_de_pensamento_nao_trava_o_ciclo():
    agente, ambiente = agente_no_ambiente()
    agente.adicionar_plano(Plano("+!", Crenca("pensar"), sempre, [crer("ideia"), alcancar("pensar")]))
    agente.adicionar_objetivo(Crenca("pensar"))
    agente.ciclo()                       # para no limite de passos por ciclo
    assert agente.ocupado()


def test_desistir_larga_a_intencao():
    agente, ambiente = agente_no_ambiente()
    agente.adicionar_plano(Plano("+!", Crenca("andar"), sempre, [fazer("passo"), alcancar("andar")]))
    agente.adicionar_plano(Plano("+", Crenca("parar"), sempre, [desistir("andar"), fazer("sentar")]))
    agente.adicionar_objetivo(Crenca("andar"))
    for _ in range(3):
        agente.ciclo()
    agente.adicionar_crenca(Crenca("parar"))
    ambiente.rodar()
    assert ambiente.feitas == ["passo", "passo", "passo", "passo", "sentar"]
    assert agente.intencoes == []


def test_desistir_pelo_programa_com_variavel():
    agente, ambiente = agente_no_ambiente()
    agente.adicionar_plano(Plano("+!", Crenca("ir", ["X"]), sempre, [fazer("passo", ["X"]), alcancar("ir", ["X"])]))
    agente.adicionar_objetivo(Crenca("ir", ["casa"]))
    agente.adicionar_objetivo(Crenca("ir", ["escola"]))
    agente.ciclo()
    assert agente.desistir(Crenca("ir", ["_"])) == 2
    assert not agente.ocupado()


# ----- percepção e comunicação -------------------------------------------------------------
def test_percepcoes_viram_crencas_e_eventos():
    agente, ambiente = agente_no_ambiente()
    agente.adicionar_plano(Plano("+", Crenca("maquina_ocupada"), sempre, [fazer("reagir")]))
    ambiente.percepcoes = [Crenca("maquina_livre")]
    agente.ciclo()
    assert agente.crencas.buscar(Crenca("maquina_livre")).fonte == "percepcao"
    ambiente.percepcoes = [Crenca("maquina_ocupada")]
    agente.ciclo()
    assert not agente.crencas.contem(Crenca("maquina_livre"))
    assert agente.crencas.contem(Crenca("maquina_ocupada"))
    assert ambiente.feitas == ["reagir"]  # o +maquina_ocupada já foi tratado no mesmo ciclo


def test_contar_guarda_a_fonte_e_gera_evento():
    ambiente = AmbienteDeTeste()
    ana = Agente("ana")
    beto = Agente("beto")
    ambiente.adicionar_agente(ana)
    ambiente.adicionar_agente(beto)
    ana.adicionar_plano(Plano("+!", Crenca("avisar"), sempre, [contar_para("beto", "chuva", [3])]))
    beto.adicionar_plano(Plano("+", Crenca("chuva", ["N"]), sempre, [fazer("abrir_guarda_chuva", ["N"])]))
    ana.adicionar_objetivo(Crenca("avisar"))
    ambiente.rodar()
    assert beto.crencas.buscar(Crenca("chuva", [3])).fonte == "ana"
    assert ambiente.feitas == ["abrir_guarda_chuva(3)"]


def test_contar_para_quem_nao_existe_falha():
    agente, ambiente = agente_no_ambiente()
    agente.adicionar_plano(Plano("+!", Crenca("g"), sempre, [contar_para("ninguem", "oi")]))
    agente.adicionar_plano(Plano("-!", Crenca("g"), sempre, [fazer("sem_destino")]))
    agente.adicionar_objetivo(Crenca("g"))
    ambiente.rodar()
    assert ambiente.feitas == ["sem_destino"]


def test_entregar_pode_ser_sobrescrito():
    class AmbienteComRadio(AmbienteDeTeste):
        """Como no RoboCup: a mensagem vai "pelo rádio" em vez de direto para o agente."""

        def __init__(self):
            super().__init__()
            self.radio = []

        def entregar(self, remetente, destino, crenca):
            self.radio.append(remetente.nome + " -> " + destino + ": " + crenca.texto())
            return True

    ambiente = AmbienteComRadio()
    agente = Agente("camisa10")
    ambiente.adicionar_agente(agente)
    agente.adicionar_plano(Plano("+!", Crenca("avisar"), sempre, [contar_para("time", "tenho_bola")]))
    agente.adicionar_objetivo(Crenca("avisar"))
    ambiente.rodar()
    assert ambiente.radio == ["camisa10 -> time: tenho_bola"]


# ----- o exemplo ----------------------------------------------------------------------------
def test_exemplo_da_sorveteria(capsys):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "exemplos"))
    import sorveteria
    sorveteria.main()
    saida = capsys.readouterr().out
    assert "=== Fim: 12 ciclos, 5 sorvetes ===" in saida
    assert "-!produzir(creme) -> plano 5" in saida
