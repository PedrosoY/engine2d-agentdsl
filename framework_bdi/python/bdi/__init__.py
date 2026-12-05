"""Biblioteca mínima de agentes BDI (crenças, desejos, intenções), no estilo do Jason.

Jeito mais simples: os agentes em AgentSpeak (.asl) e o mundo em Python.

    import bdi
    from bdi import Ambiente, Crenca

    class Casa(Ambiente):
        def perceber(self, agente): ...            # o que o agente vê
        def aspirar(self, agente, comodo): ...     # a ação aspirar(C) do .asl

    robo = bdi.ler_asl("robo.asl")          # como o pandas.read_csv
    casa = Casa()
    casa.adicionar_agente(robo)
    casa.rodar()

    robo.listar_crencas()                    # [bateria(80), ja_estava_limpo(cozinha)]
    robo.valor("bateria")                    # 80
    robo.consultar("sujo(C)")                # [{"C": "sala"}, ...]
    robo.crer("visita_chegando")             # muda o agente pelo seu programa

Outra opção: montar o agente pelo código, sem criar o .asl antes (o texto é o mesmo AgentSpeak):

    robo = bdi.Agente("robo")
    robo.adicionar_plano("+!limpar(C) : sujo(C) & tem_bateria <- aspirar(C).")
    robo.dar_objetivo("limpar_casa")
    robo.salvar_asl("agentes/robo.asl")      # opcional: grava o .asl para usar depois
"""

from .agente import Agente, Intencao, Quadro
from .ambiente import Ambiente
from .asl import ErroASL, ler_arquivo, ler_asl, ler_literal, ler_texto
from .crencas import BaseDeCrencas, Crenca, eh_variavel, formatar_termo, substituir, unificar
from .planos import (ADICIONOU_CRENCA, NOVO_OBJETIVO, OBJETIVO_FALHOU, REMOVEU_CRENCA, Evento,
                     Opcao, Passo, Plano, alcancar, contar_para, crer, desistir, esquecer, fazer,
                     interno, sempre)
