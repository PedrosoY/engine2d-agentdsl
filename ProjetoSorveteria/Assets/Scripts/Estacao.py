"""Estação da fábrica (armazém, máquina, coberturas, bancada, balcão): onde os robôs trabalham.

Fica na cena (montada no editor). Um robô por vez usa a estação; os outros esperam a vez.
"""
from engine2d import Componente

NOMES = {"armazem": "Armazém", "maquina": "Máquina", "coberturas": "Coberturas", "bancada": "Bancada",
         "balcao": "Balcão"}


class Estacao(Componente):
    CAMPOS = {"nome_dsl": "str", "lado": "float"}
    nome_dsl = ""
    lado = 1.0          # 1 = o robô para em cima da estação, -1 = embaixo (balcão)

    def iniciar(self):
        self.cena.servicos.setdefault("estacoes", {})[self.nome_dsl] = self
        self.ocupante = None
        self.progresso = 0.0
        self.item = None          # bancada: o sorvete que está nela
        self.usos = 0             # máquina: sorvetes desde a última limpeza
        self.entupida = False

    def ponto(self, desvio=0.0):
        """Onde o robô fica para usar a estação (vários robôs ficam lado a lado)."""
        x, y = self.transform.posicao_mundo
        return x + desvio, y + 78 * self.lado

    def reiniciar(self):
        self.ocupante = None
        self.progresso = 0.0
        self.item = None
        self.usos = 0
        self.entupida = False

    def desenhar_ui(self, ui):
        if not self.gameobject.ativo:
            return
        x, y = ui.mundo_para_tela(*self.transform.posicao_mundo)
        ui.texto(x, y + 40 * (1 if self.lado > 0 else -1) + (0 if self.lado > 0 else -4), NOMES.get(self.nome_dsl, ""),
                 12, ancora="center", cor=(255, 245, 225))
        if self.ocupante is not None and self.progresso > 0:
            ui.barra((x - 30, y - 50 * self.lado - 4, 60, 7), self.progresso, cor=(120, 220, 140))
        if self.nome_dsl == "maquina" and self.usos:
            limite = self.cena.servicos["loja"].fase["maquina_entope"]
            if limite:
                cor = (255, 90, 80) if self.entupida else ((255, 200, 80) if self.usos >= limite else (230, 230, 230))
                ui.texto(x + 30, y - 30, "ENTUPIU" if self.entupida else f"{self.usos}/{limite}", 12,
                         ancora="midleft", cor=cor, negrito=True)
        if self.item is not None:
            from Cardapio import ICONES, icone_item
            ui.desenhar_imagem(icone_item(self.item), x, y - 4, tamanho=30)
            if self.item["cobertura"]:
                ui.desenhar_imagem(ICONES[self.item["cobertura"]], x + 14, y - 16, tamanho=16)
