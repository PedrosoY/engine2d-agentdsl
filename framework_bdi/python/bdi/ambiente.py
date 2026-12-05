"""O ambiente: o "mundo" onde os agentes vivem.

A biblioteca não sabe nada do seu mundo. Você herda de Ambiente e escreve:
  perceber(agente)             -> lista de Crenca que o agente vê agora
  um método para cada AÇÃO     -> o nome do método é o nome da ação no .asl:
                                  aspirar(C) no .asl chama  def aspirar(self, agente, comodo)
                                  (devolver False = a ação falhou; qualquer outra coisa = deu certo)
  um método para cada CONDIÇÃO -> usada no contexto de um plano:
                                  tem_bateria no .asl chama  def tem_bateria(self, agente)
                                  (devolve True ou False)

Quem prefere decidir tudo num lugar só pode sobrescrever executar(agente, acao).
"""

import inspect


class Ambiente:
    def __init__(self):
        self.agentes = []
        self.ciclo_atual = 0

    # ----- o que o seu programa escreve -----------------------------------------------
    def perceber(self, agente):
        """O que o agente vê agora. Sem percepção nenhuma, se você não escrever."""
        return []

    def executar(self, agente, acao):
        """Chama o método com o nome da ação: aspirar(sala) -> self.aspirar(agente, "sala")."""
        metodo = self.metodo(acao.predicado)
        if metodo is None:
            print("  [" + agente.nome + "] o ambiente nao tem a acao " + acao.predicado)
            return False
        return metodo(agente, *acao.argumentos) is not False

    # ----- agentes ---------------------------------------------------------------------
    def adicionar_agente(self, agente):
        """Põe o agente neste mundo. Se ele veio de um .asl, confere na hora se cada ação
        tem um método aqui: um erro de digitação aparece antes de rodar, com a linha do .asl."""
        self.agentes.append(agente)
        agente.ambiente = self
        self.verificar_acoes(agente)
        return agente

    def criar_agente(self, nome, arquivo_asl, rastro=False):
        """Atalho: ler_asl + adicionar_agente."""
        from .asl import ler_asl
        return self.adicionar_agente(ler_asl(arquivo_asl, nome, rastro))

    def verificar_acoes(self, agente):
        from .asl import ErroASL
        for nome, quantos, onde in agente.acoes_usadas:
            if self.metodo(nome) is None:
                raise ErroASL(f"{onde}: a ação {nome} não existe no ambiente {type(self).__name__} "
                              f"(crie o método def {nome}(self, agente, ...))")
            if not self.aceita_argumentos(nome, quantos):
                raise ErroASL(f"{onde}: a ação {nome} tem {quantos} argumento(s) no .asl, mas o "
                              f"método {type(self).__name__}.{nome} não aceita isso")

    def agente(self, nome):
        """O agente com esse nome (ou None). O mesmo que buscar_agente."""
        return self.buscar_agente(nome)

    # ----- métodos achados pelo nome ----------------------------------------------------
    def metodo(self, nome):
        """O método do seu ambiente com este nome, ou None. Os da própria biblioteca
        (rodar, perceber...) e os que começam com _ não contam como ação."""
        if nome.startswith("_") or hasattr(Ambiente, nome):
            return None
        metodo = getattr(self, nome, None)
        return metodo if callable(metodo) else None

    def aceita_argumentos(self, nome, quantos):
        """O método 'nome' pode ser chamado com (agente + 'quantos' argumentos)?"""
        try:
            inspect.signature(self.metodo(nome)).bind(None, *([None] * quantos))
            return True
        except TypeError:
            return False

    def avaliar_condicao(self, agente, nome, argumentos):
        """Condição do contexto: chama o método e devolve True/False (None se não existe)."""
        metodo = self.metodo(nome)
        if metodo is None or not self.aceita_argumentos(nome, len(argumentos)):
            return None
        return bool(metodo(agente, *argumentos))

    # ----- pronto para usar -----------------------------------------------------------
    def buscar_agente(self, nome):
        for agente in self.agentes:
            if agente.nome == nome:
                return agente
        return None

    def entregar(self, remetente, destino, crenca):
        """Leva a mensagem de um agente a outro. False se o destino não existe.

        Esta versão entrega na memória, para agentes no mesmo programa. Sobrescreva
        se a mensagem tem que ir pela rede (ex.: no RoboCup, vira um comando "say";
        quando chega um "hear", o seu ambiente chama agente.receber(crenca, remetente)).
        """
        agente = self.buscar_agente(destino)
        if agente is None:
            return False
        agente.receber(crenca, remetente.nome)
        return True

    def rodar(self, maximo_de_ciclos=1000):
        """Para mundos simulados por você: um ciclo de cada agente por vez, até ninguém
        ter mais nada a fazer. Devolve quantos ciclos rodaram.

        Num simulador que manda no tempo (RoboCup, jogo em tempo real), não use rodar:
        chame agente.ciclo() a cada ciclo do simulador.
        """
        for ciclo in range(1, maximo_de_ciclos + 1):
            self.ciclo_atual = ciclo
            for agente in self.agentes:
                agente.ciclo()
            if not any(agente.ocupado() for agente in self.agentes):
                return ciclo
        return maximo_de_ciclos
