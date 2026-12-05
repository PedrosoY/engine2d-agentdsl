"""Exemplo: a fábrica de sorvete.

O sorveteiro quer fazer 5 sorvetes. Ele percebe o estoque de leite e o estado
da máquina (livre, ocupada ou quebrada) e tem um plano para cada estado.
Quando o leite acaba, o objetivo falha e o plano de falha pede leite ao
estoquista, que entrega e avisa de volta.

Os agentes estão em AgentSpeak: agentes/sorveteiro.asl e agentes/estoquista.asl.
Aqui fica só o mundo.

Rodar (de dentro de framework_bdi/python):   python exemplos/sorveteria.py
A versão em C++ (cpp/exemplos/sorveteria.cpp) usa os mesmos .asl e imprime a mesma saída.
"""

import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, ".."))
PASTA_AGENTES = os.path.join(AQUI, "..", "..", "agentes")

import bdi  # noqa: E402
from bdi import Ambiente, Crenca  # noqa: E402

LEITE_POR_SORVETE = 5


class Fabrica(Ambiente):
    """O mundo: quanto leite há e como está a máquina."""

    def __init__(self):
        super().__init__()
        self.leite = 20
        self.maquina = "livre"          # livre, ocupada ou quebrada
        self.sorvetes_feitos = 0

    # ----- percepções ---------------------------------------------------------------------
    def perceber(self, agente):
        if agente.nome != "sorveteiro":
            return []                   # o estoquista não olha a máquina
        return [Crenca("estoque", ["leite", self.leite]),
                Crenca("maquina_" + self.maquina)]

    # ----- ações (o nome do método é o nome da ação no .asl) -------------------------------
    def fazer_sorvete(self, agente, sabor):
        if self.maquina != "livre" or self.leite < LEITE_POR_SORVETE:
            return False
        self.leite -= LEITE_POR_SORVETE
        self.sorvetes_feitos += 1
        # a terceira produção quebra a máquina (para mostrar o plano de conserto)
        self.maquina = "quebrada" if self.sorvetes_feitos == 3 else "ocupada"

    def esperar(self, agente):
        self.maquina = "livre"

    def consertar_maquina(self, agente):
        self.maquina = "livre"

    def entregar_leite(self, agente):
        self.leite += 20

    # ----- toda ação passa por aqui: mostra o que aconteceu --------------------------------
    def executar(self, agente, acao):
        deu_certo = super().executar(agente, acao)
        resultado = "leite=" + str(self.leite) + " maquina=" + self.maquina if deu_certo else "FALHOU"
        print("ciclo " + str(self.ciclo_atual) + ": " + agente.nome + " faz " + acao.texto()
              + " -> " + resultado)
        return deu_certo


def main():
    sorveteiro = bdi.ler_asl(os.path.join(PASTA_AGENTES, "sorveteiro.asl"), rastro=True)
    estoquista = bdi.ler_asl(os.path.join(PASTA_AGENTES, "estoquista.asl"), rastro=True)
    fabrica = Fabrica()
    fabrica.adicionar_agente(sorveteiro)
    fabrica.adicionar_agente(estoquista)

    print("=== Fabrica de sorvete ===")
    ciclos = fabrica.rodar(200)

    print("=== Fim: " + str(ciclos) + " ciclos, " + str(fabrica.sorvetes_feitos) + " sorvetes ===")
    print("Crencas do sorveteiro:")
    for crenca in sorveteiro.listar_crencas():
        print("  " + crenca.texto() + "  (fonte: " + crenca.fonte + ")")


if __name__ == "__main__":
    main()
