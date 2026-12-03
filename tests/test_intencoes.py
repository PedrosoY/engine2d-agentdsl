"""Modo com intenções da AgentDSL: ações que levam tempo, subobjetivos e falhas (-!g)."""
from agentdsl.interpretador import PENDENTE, SistemaAgentes
from agentdsl.semantica import ATOMO, Assinatura


class Ambiente:
    """Cada ação fica pendente até o teste concluir. ``falhar`` = nomes que falham uma vez."""

    def __init__(self, falhar=()):
        self.feitas, self.esperas, self.falhar = [], [], list(falhar)

    def executar(self, agente, nome, args):
        self.feitas.append(nome if not args else f"{nome}({','.join(map(str, args))})")
        self.esperas.append((nome, agente.esperar_acao()))
        return PENDENTE

    def concluir_tudo(self):
        while self.esperas:
            nome, e = self.esperas.pop(0)
            if nome in self.falhar:
                self.falhar.remove(nome)
                e.concluir(False, "quebrou")
            else:
                e.concluir(True)


ACOES = {n: Assinatura(tuple(ATOMO for _ in range(k)), "") for n, k in
         (("pegar", 0), ("sorvete", 1), ("entregar", 0), ("jogar_fora", 0), ("dancar", 0))}


def rodar(fonte, amb, objetivo="produzir", passos=40):
    sis = SistemaAgentes(fonte, ambiente=amb, acoes=ACOES, intencoes=True)
    sis.iniciar()
    ag = sis.agentes["robo"]
    ag.objetivo(objetivo)
    for _ in range(passos):
        sis.passo()
        amb.concluir_tudo()
    return ag


def test_acao_pausa_o_plano_e_subobjetivo_espera():
    amb = Ambiente()
    rodar("agente robo {\n+!produzir <- !montar; entregar.\n+!montar <- pegar; sorvete(creme).\n}", amb)
    assert amb.feitas == ["pegar", "sorvete(creme)", "entregar"]


def test_falha_vai_para_o_menos_objetivo_e_continua_depois():
    amb = Ambiente(falhar=["pegar"])
    rodar("agente robo {\n+!produzir <- !montar; entregar.\n+!montar <- pegar; sorvete(creme).\n"
          "-!montar <- jogar_fora; !montar.\n}", amb)
    assert amb.feitas == ["pegar", "jogar_fora", "pegar", "sorvete(creme)", "entregar"]


def test_repetir_para_sempre_nao_cresce_a_pilha():
    amb = Ambiente()
    ag = rodar("agente robo {\n+!produzir <- pegar; entregar; !produzir.\n}", amb, passos=300)
    assert len(amb.feitas) > 200
    assert len(ag.intencoes) == 1 and len(ag.intencoes[0].quadros) <= 2


def test_falha_sem_tratamento_para_a_intencao():
    amb = Ambiente(falhar=["pegar"])
    ag = rodar("agente robo {\n+!produzir <- pegar; entregar.\n}", amb)
    assert amb.feitas == ["pegar"] and not ag.intencoes


def test_falha_sobe_ate_o_objetivo_de_fora():
    amb = Ambiente(falhar=["sorvete"])
    rodar("agente robo {\n+!produzir <- !montar; entregar.\n+!montar <- pegar; sorvete(creme).\n"
          "-!produzir <- dancar.\n}", amb)
    assert amb.feitas == ["pegar", "sorvete(creme)", "dancar"]


def test_corpo_verdadeiro_nao_faz_nada():
    amb = Ambiente()
    rodar("agente robo {\n+!produzir <- !cobrir; entregar.\n+!cobrir <- verdadeiro.\n}", amb)
    assert amb.feitas == ["entregar"]


def test_uma_intencao_por_vez():
    amb = Ambiente()
    sis = SistemaAgentes("agente robo {\n+recado(X) <- pegar; sorvete(X).\n}", ambiente=amb, acoes=ACOES,
                         intencoes=True)
    ag = sis.agentes["robo"]
    from agentdsl.interpretador import Simbolo
    ag.adicionar("recado", (Simbolo("a"),))
    ag.adicionar("recado", (Simbolo("b"),))
    for _ in range(10):
        sis.passo()
        amb.concluir_tudo()
    assert amb.feitas == ["pegar", "sorvete(a)", "pegar", "sorvete(b)"]
