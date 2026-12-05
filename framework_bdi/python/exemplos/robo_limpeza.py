"""Exemplo do tutorial: o robô de limpeza.

Uma casa com três cômodos. O robô quer deixar a casa limpa: aspira o que está
sujo e, quando a bateria está baixa, recarrega antes. No fim, avisa o dono,
que agradece.

Os agentes estão em AgentSpeak: agentes/robo.asl e agentes/dono.asl.
Aqui fica só o mundo: o que os agentes percebem e o que cada ação faz.

Rodar (de dentro de framework_bdi/python):   python exemplos/robo_limpeza.py
A versão em C++ (cpp/exemplos/robo_limpeza.cpp) usa os mesmos .asl e imprime a mesma saída.
O passo a passo está em python/Tutorial_BDI_Python.pdf.
"""

import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, ".."))
PASTA_AGENTES = os.path.join(AQUI, "..", "..", "agentes")

import bdi  # noqa: E402
from bdi import Ambiente, Crenca  # noqa: E402


class Casa(Ambiente):
    def __init__(self):
        super().__init__()
        self.comodos = {"sala": "sujo", "quarto": "sujo", "cozinha": "limpo"}
        self.bateria = 30

    # ----- percepções: o que o agente vê ---------------------------------------------------
    def perceber(self, agente):
        if agente.nome != "robo":
            return []                                   # o dono não olha a casa
        percepcoes = [Crenca("bateria", [self.bateria])]
        for comodo, estado in self.comodos.items():
            if estado == "sujo":
                percepcoes.append(Crenca("sujo", [comodo]))
        return percepcoes

    # ----- ações: aspirar(C) no .asl chama aspirar(agente, C) aqui -------------------------
    def aspirar(self, agente, comodo):
        if self.bateria < 20:
            return False                                # False = a ação falhou
        self.comodos[comodo] = "limpo"
        self.bateria -= 20

    def recarregar(self, agente):
        self.bateria = 100

    def agradecer(self, agente):
        pass

    # ----- condições: tem_bateria no contexto chama este método ----------------------------
    def tem_bateria(self, agente):
        return self.bateria >= 20

    # ----- só para ver o que acontece: toda ação passa por aqui ------------------------------
    def executar(self, agente, acao):
        deu_certo = super().executar(agente, acao)      # chama o método da ação
        resultado = "FALHOU"
        if deu_certo:
            resultado = "bateria=" + str(self.bateria) if agente.nome == "robo" else "ok"
        print("ciclo " + str(self.ciclo_atual) + ": " + agente.nome + " faz " + acao.texto()
              + " -> " + resultado)
        return deu_certo


def main():
    # 1. ler os agentes (como o pandas lê uma tabela); rastro=True mostra cada plano escolhido
    robo = bdi.ler_asl(os.path.join(PASTA_AGENTES, "robo.asl"), rastro=True)
    dono = bdi.ler_asl(os.path.join(PASTA_AGENTES, "dono.asl"), rastro=True)

    # 2. pôr os agentes no mundo e rodar até ninguém ter mais nada a fazer
    casa = Casa()
    casa.adicionar_agente(robo)
    casa.adicionar_agente(dono)
    ciclos = casa.rodar(50)

    # 3. olhar o que os agentes sabem no fim
    print("Fim em " + str(ciclos) + " ciclos. Crencas do robo:")
    for crenca in robo.listar_crencas():
        print("  " + crenca.texto() + "  (fonte: " + crenca.fonte + ")")
    print("Bateria no fim: " + str(robo.valor("bateria")))
    print("Ainda tem algo sujo? " + ("sim" if robo.acredita("sujo(_)") else "nao"))


if __name__ == "__main__":
    main()
