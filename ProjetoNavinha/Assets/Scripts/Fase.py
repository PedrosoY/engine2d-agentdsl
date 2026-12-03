"""Liga a fase ao diretor da DSL: diz onde os inimigos nascem, conta quantos estão na tela
(percepção inimigos(N) do agente diretor) e troca o setor (fundo, luz ambiente, nome no placar)."""
from engine2d import Componente

import Navinha as N


class Fase(Componente):
    CAMPOS = {"musica": "str", "volume_musica": "float"}
    musica = ""
    volume_musica = 0.4

    def iniciar(self):
        self._contagem = None
        self.setor = 1
        if self.musica:
            self.motor.audio.musica(self.musica, self.volume_musica)

    def atualizar(self, dt):
        srv = self.cena.servicos.get("agentes")
        if srv is None:
            return
        if srv.ponto_de_invocacao is None:
            srv.ponto_de_invocacao = lambda modelo: (N.x_aleatorio(50), N.CIMA + 50)
        n = len(self.cena.com_tag("inimigo"))
        if n != self._contagem:
            self._contagem = n
            go = self.cena.encontrar("agente diretor")
            corpo = go.obter("ComportamentoAgente") if go else None
            if corpo is not None and getattr(corpo, "ag", None) is not None:
                corpo.perceber({("inimigos", (n,))})

    def mudar_setor(self, n):
        """Ação setor(N) da DSL: o fundo e a cor da luz ambiente mudam; o placar mostra o nome."""
        if n not in N.SETORES:
            return
        self.setor = n
        nome, fundo, cor = N.SETORES[n]
        go = self.cena.encontrar("Fundo")
        rolante = go.obter("FundoRolante") if go is not None else None
        if rolante is not None:
            rolante.imagem = fundo
            rolante.velocidade_y = -45 - 15 * (n - 1)      # cada setor passa um pouco mais rápido
        go = self.cena.encontrar("Luz ambiente")
        luz = go.obter("Luz2D") if go is not None else None
        if luz is not None:
            luz.cor = cor
        h = N.hud(self.cena)
        if h is not None:
            h.setor = (n, nome)
