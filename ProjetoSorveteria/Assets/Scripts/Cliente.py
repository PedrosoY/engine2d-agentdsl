"""Cliente: entra pela porta, espera na fila do balcão com o pedido no balão e vai embora
(contente, com o sorvete, ou bravo, quando a paciência acaba). A Loja cria e posiciona os clientes."""
import math

from engine2d import Componente
from Cardapio import ICONES

PORTA = (-40.0, 610.0)


class Cliente(Componente):
    velocidade = 170.0
    pedido = None            # {"sabor": ..., "cobertura": ... | None}
    paciencia = 60.0
    total = 60.0
    numero = 0               # número que o cliente pega na porta (aparece na plaquinha)
    mudar_em = None
    mudou = 0.0
    perguntas = ()
    estado = "chegando"      # chegando -> esperando -> saindo
    alvo = None
    humor = ""               # "feliz" | "bravo" (ao sair)
    t = 0.0

    def iniciar(self):
        self.perguntas = []      # robôs que perguntaram o pedido (mais de um = cliente irritado)
        self.mudar_em = None     # segundos até mudar de ideia (fases em que o cliente muda o sabor)
        self.mudou = 0.0         # tempo do destaque "mudei!" no balão

    def ir_para(self, x, y):
        self.alvo = (x, y)

    def sair(self, humor):
        self.estado, self.humor = "saindo", humor
        self.alvo = PORTA

    @property
    def na_loja(self):
        return self.estado != "saindo" and not self.gameobject.destruido

    def atualizar(self, dt):
        self.t += dt
        if self.estado == "esperando":
            self.paciencia -= dt
        self.mudou = max(0.0, self.mudou - dt)
        if self.alvo is None:
            return
        x, y = self.transform.x, self.transform.y
        dx, dy = self.alvo[0] - x, self.alvo[1] - y
        d = math.hypot(dx, dy)
        passo = self.velocidade * dt
        r = self.obter("SpriteRenderer")
        if d <= passo:
            self.transform.x, self.transform.y = self.alvo
            self.transform.rotacao = 0
            if self.estado == "chegando":
                self.estado = "esperando"
            elif self.estado == "saindo":
                self.gameobject.destruir()
            return
        self.transform.x += dx / d * passo
        self.transform.y += dy / d * passo
        self.transform.rotacao = math.sin(self.t * 16) * 5
        if r is not None and abs(dx) > 1:
            r.virar_x = dx < 0

    def desenhar_ui(self, ui):
        if self.pedido is None:
            return
        x, y = ui.mundo_para_tela(self.transform.x, self.transform.y)
        if self.estado == "saindo":
            cor = (120, 230, 130) if self.humor == "feliz" else (255, 110, 100)
            ui.texto(x, y - 44, ":)" if self.humor == "feliz" else ":(", 18, ancora="center", cor=cor, negrito=True)
            return
        ped = self.pedido
        icones = [ICONES[ped["sabor"]]] + [ICONES[ped[k]] for k in ("calda", "cobertura") if ped[k]]
        w = 10 + 20 * len(icones)
        # balão cinza = ninguém perguntou ainda; branco = alguém já sabe o pedido
        ui.retangulo((x - w // 2, y - 72, w, 28), (250, 250, 245) if self.perguntas else (190, 192, 196),
                     borda=(80, 150, 255) if self.mudou > 0 else (60, 50, 50), raio=8)
        for k, ic in enumerate(icones):
            ui.desenhar_imagem(ic, x - w // 2 + 15 + 20 * k, y - 58, tamanho=22 if k == 0 else 17)
        if self.estado == "esperando":
            f = max(0.0, self.paciencia / self.total)
            cor = (110, 220, 120) if f > 0.5 else ((250, 200, 70) if f > 0.25 else (250, 90, 80))
            ui.barra((x - 22, y - 38, 44, 5), f, cor=cor)
        ui.retangulo((x - 14, y - 92, 28, 16), (255, 236, 150), borda=(90, 70, 30), raio=3)
        ui.texto(x, y - 84, f"#{self.numero}", 11, ancora="center", negrito=True, cor=(70, 50, 20), sombra=False)
        if len(self.perguntas) > 1:
            ui.texto(x + 17, y - 84, f"x{len(self.perguntas)}", 12, ancora="midleft", negrito=True,
                     cor=(255, 140, 90))
