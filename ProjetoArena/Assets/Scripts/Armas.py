"""Projéteis, serras, onda de choque, facas, aura de fogo e relâmpago + as ações da DSL usadas pelas
armas e pelos inimigos que atiram.

As armas em si (quando atirar, quanto dano por nível) estão em Assets/Agentes/arena.agt.
"""
import math
import random

from Comum import faiscas
from engine2d import Colisor, Componente, CorpoRigido, EmissorParticulas, SpriteRenderer, TempoDeVida
from engine2d.projeto import acao_dsl

EFEITOS = "Assets/Sprites/Efeitos/"
BALA = EFEITOS + "bala.png"
FOGO = EFEITOS + "fogo.png"
SERRA = EFEITOS + "serra.png"
ANEL = EFEITOS + "anel.png"
FACA = EFEITOS + "faca.png"
MAGIA = EFEITOS + "magia.png"
CHAMA = EFEITOS + "chama.png"
CIRCULO = EFEITOS + "circulo.png"
RASTRO = EFEITOS + "rastro.png"

# camadas físicas dos inimigos (a horda, os enxames que não se empurram e os fantasmas)
CAMADAS_INIMIGAS = {"inimigo", "enxame", "fantasma"}


def inimigos_no_circulo(cena, x, y, raio):
    return [c for c in cena.fisica.consultar_circulo(x, y, raio) if c.camada_fisica in CAMADAS_INIMIGAS]


def ferir(colisor, dano):
    ini = colisor.gameobject.obter("Inimigo")
    if ini:
        ini.receber_dano(dano)


class Projetil(Componente):
    CAMPOS = {"dano": "float", "perfuracao": "int", "alvo": "str"}
    dano = 5.0
    perfuracao = 1
    alvo = "inimigo"      # "inimigo" (qualquer camada inimiga) ou "jogador"

    def iniciar(self):
        self.atingidos = set()

    def ao_entrar_colisao(self, outro):
        if self.perfuracao <= 0:
            return
        if self.alvo == "inimigo":
            if outro.camada_fisica not in CAMADAS_INIMIGAS:
                return
        elif outro.camada_fisica != self.alvo:
            return
        go = outro.gameobject
        if go.id in self.atingidos:
            return
        self.atingidos.add(go.id)
        if self.alvo == "inimigo":
            ferir(outro, self.dano)
        else:
            j = go.obter("Jogador")
            if j:
                j.ferir(self.dano)
        self.perfuracao -= 1
        if self.perfuracao <= 0:
            self.gameobject.destruir()


class Serra(Componente):
    """Lâmina que orbita o jogador: é filha de um pivô que gira (hierarquia de objetos)."""

    CAMPOS = {"dano": "float"}
    dano = 8.0

    def iniciar(self):
        self.recarga = {}

    def atualizar(self, dt):
        self.transform.rotacao += 720 * dt
        for k in list(self.recarga):
            self.recarga[k] -= dt
            if self.recarga[k] <= 0:
                del self.recarga[k]

    def ao_entrar_colisao(self, outro):
        if outro.camada_fisica not in CAMADAS_INIMIGAS:
            return
        go = outro.gameobject
        if go.id in self.recarga:
            return
        self.recarga[go.id] = 0.5
        ferir(outro, self.dano)


class Girar(Componente):
    CAMPOS = {"velocidade": "float"}
    velocidade = 180.0

    def atualizar(self, dt):
        self.transform.rotacao += self.velocidade * dt


class Anel(Componente):
    """Efeito visual da onda de choque: cresce e some."""
    CAMPOS = {"raio": "float"}
    raio = 150.0

    def iniciar(self):
        self.t = 0.0
        self.render = self.obter("SpriteRenderer")

    def atualizar(self, dt):
        self.t += dt
        f = min(1.0, self.t / 0.3)
        s = (self.raio * 2 / 256) * (0.3 + 0.7 * f)
        self.transform.escala_x = self.transform.escala_y = s
        self.render.cor = (1, 1, 1, 1 - f)
        if f >= 1:
            self.gameobject.destruir()


class Clarao(Componente):
    """Brilho rápido (relâmpago): começa forte e apaga em ``duracao`` segundos."""
    CAMPOS = {"duracao": "float"}
    duracao = 0.25

    def iniciar(self):
        self.t = 0.0
        self.render = self.obter("SpriteRenderer")
        self.cor0 = tuple(self.render.cor)

    def atualizar(self, dt):
        self.t += dt
        f = min(1.0, self.t / self.duracao)
        r, g, b, a = self.cor0
        self.render.cor = (r, g, b, a * (1 - f))
        if f >= 1:
            self.gameobject.destruir()


def criar_projetil(cena, x, y, ang, vel, dano, perfuracao, alvo, imagem, escala=1.0, camada_fisica="projetil",
                   cor=(1, 1, 1, 1), aditivo=False):
    rad = math.radians(ang)
    cena.criar("projétil", x, y, rotacao=ang, escala=escala, componentes=[
        SpriteRenderer(imagem=imagem, camada=4, cor=cor, aditivo=aditivo),
        CorpoRigido(vx=math.cos(rad) * vel, vy=math.sin(rad) * vel, cinematico=True),
        Colisor(raio=8, gatilho=True, camada_fisica=camada_fisica),
        Projetil(dano=dano, perfuracao=int(perfuracao), alvo=alvo),
        TempoDeVida(segundos=1.6)])


# ---------------------------------------------------------------------------------------
# Ações da DSL (corpo = ComportamentoAgente do objeto que executou a ação)
# ---------------------------------------------------------------------------------------
@acao_dsl("atirar_mais_proximo", "num", "num", "num", "num",
          descricao="tiros nos inimigos mais próximos (dano, velocidade, quantidade, perfuração)")
def atirar_mais_proximo(corpo, agente, dano, vel, qtd, perfura):
    cena = corpo.cena
    g = cena.servicos["gerente"]
    jx, jy = g.jogador_go.transform.posicao_mundo
    inimigos = []
    for c in inimigos_no_circulo(cena, jx, jy, 650):
        cx, cy = c.centro()
        inimigos.append(((cx - jx) ** 2 + (cy - jy) ** 2, cx, cy))
    if not inimigos:
        return
    inimigos.sort()
    for i in range(max(1, int(qtd))):
        _, cx, cy = inimigos[i % len(inimigos)]
        ang = math.degrees(math.atan2(cy - jy, cx - jx)) + (0 if i < len(inimigos) else random.uniform(-12, 12))
        criar_projetil(cena, jx, jy, ang, vel, dano * g.jogador.multiplicador_dano, perfura, "inimigo", BALA, 0.9)


@acao_dsl("atirar_direcao", "num", "num", "num", "num",
          descricao="facas para onde o jogador está virado (dano, velocidade, quantidade, perfuração)")
def atirar_direcao(corpo, agente, dano, vel, qtd, perfura):
    cena = corpo.cena
    g = cena.servicos["gerente"]
    jx, jy = g.jogador_go.transform.posicao_mundo
    base = g.jogador_go.transform.rotacao
    qtd = max(1, int(qtd))
    for i in range(qtd):
        ang = base + (i - (qtd - 1) / 2) * 9          # leque de facas
        criar_projetil(cena, jx, jy, ang, vel, dano * g.jogador.multiplicador_dano, perfura, "inimigo", FACA, 0.7)


@acao_dsl("atirar_no_jogador", "num", "num", descricao="projétil inimigo (dano, velocidade)")
def atirar_no_jogador(corpo, agente, dano, vel):
    cena = corpo.cena
    g = cena.servicos["gerente"]
    x, y = corpo.transform.posicao_mundo
    jx, jy = g.jogador_go.transform.posicao_mundo
    ang = math.degrees(math.atan2(jy - y, jx - x))
    corpo.transform.rotacao = ang
    criar_projetil(cena, x, y, ang, vel, dano, 1, "jogador", FOGO, 0.7, camada_fisica="projetil_inimigo")


@acao_dsl("atirar_magia", "num", "num", "num",
          descricao="bolas de magia no jogador (dano, velocidade, quantidade); 8 ou mais = em círculo")
def atirar_magia(corpo, agente, dano, vel, qtd):
    cena = corpo.cena
    g = cena.servicos["gerente"]
    x, y = corpo.transform.posicao_mundo
    jx, jy = g.jogador_go.transform.posicao_mundo
    mira = math.degrees(math.atan2(jy - y, jx - x))
    qtd = max(1, int(qtd))
    for i in range(qtd):
        ang = mira + (360 * i / qtd if qtd >= 8 else (i - (qtd - 1) / 2) * 14)
        criar_projetil(cena, x, y, ang, vel, dano, 1, "jogador", MAGIA, 0.55, camada_fisica="projetil_inimigo",
                       cor=(0.8, 0.45, 1.0, 1.0), aditivo=True)


@acao_dsl("serras", "num", "num", "num", "num", descricao="serras orbitando o jogador (qtd, dano, raio, velocidade)")
def serras(corpo, agente, qtd, dano, raio, vel):
    cena = corpo.cena
    g = cena.servicos["gerente"]
    j = g.jogador_go
    antigo = cena.encontrar("Pivô das serras")
    if antigo is not None:
        antigo.destruir()
    pivo = cena.criar("Pivô das serras", 0, 0, pai=j, componentes=[Girar(velocidade=float(vel))])
    qtd = max(1, int(qtd))
    for i in range(qtd):
        a = 2 * math.pi * i / qtd
        cena.criar(f"serra {i + 1}", math.cos(a) * raio, math.sin(a) * raio, pai=pivo, escala=0.8,
                   componentes=[SpriteRenderer(imagem=SERRA, camada=4),
                                Colisor(raio=22, gatilho=True, camada_fisica="projetil"),
                                Serra(dano=float(dano) * g.jogador.multiplicador_dano)])


@acao_dsl("onda_de_choque", "num", "num", descricao="dano em área em volta do jogador (dano, raio)")
def onda_de_choque(corpo, agente, dano, raio):
    cena = corpo.cena
    g = cena.servicos["gerente"]
    jx, jy = g.jogador_go.transform.posicao_mundo
    for c in inimigos_no_circulo(cena, jx, jy, float(raio)):
        ferir(c, float(dano) * g.jogador.multiplicador_dano)
    cena.criar("onda", jx, jy, componentes=[SpriteRenderer(imagem=ANEL, camada=5), Anel(raio=float(raio))])


@acao_dsl("aura", "num", descricao="liga/aumenta a aura de fogo em volta do jogador (raio)")
def aura(corpo, agente, raio):
    """A aura é filha do jogador: um círculo translúcido e um emissor de chamas (partículas)."""
    cena = corpo.cena
    g = cena.servicos["gerente"]
    raio = float(raio)
    g.raio_aura = raio
    antiga = cena.encontrar("Aura de fogo")
    if antiga is not None:
        antiga.destruir()
    cena.criar("Aura de fogo", 0, 0, pai=g.jogador_go, componentes=[
        SpriteRenderer(imagem=CIRCULO, camada=1, cor=(1.0, 0.35, 0.05, 0.28),
                       largura=raio * 2, altura=raio * 2, receber_luz=False),
        EmissorParticulas(imagem=CHAMA, taxa=raio * 0.6, vida=0.6, vida_variacao=0.3, velocidade=raio / 0.7,
                          velocidade_variacao=0.6, tamanho_inicial=0.55, tamanho_final=0.1,
                          cor_inicial=(1.0, 0.55, 0.1, 0.95), cor_final=(0.9, 0.1, 0.0, 0.0), camada=5,
                          max_particulas=600, receber_luz=False)])


@acao_dsl("queimar", "num", descricao="dano da aura de fogo em quem estiver dentro dela (dano)")
def queimar(corpo, agente, dano):
    cena = corpo.cena
    g = cena.servicos["gerente"]
    raio = getattr(g, "raio_aura", 0)
    if raio <= 0:
        return
    jx, jy = g.jogador_go.transform.posicao_mundo
    for c in inimigos_no_circulo(cena, jx, jy, raio):
        ferir(c, float(dano) * g.jogador.multiplicador_dano)


@acao_dsl("relampago", "num", "num", descricao="raios em inimigos aleatórios perto do jogador (dano, quantidade)")
def relampago(corpo, agente, dano, qtd):
    cena = corpo.cena
    g = cena.servicos["gerente"]
    jx, jy = g.jogador_go.transform.posicao_mundo
    alvos = inimigos_no_circulo(cena, jx, jy, 520)
    random.shuffle(alvos)
    for c in alvos[:max(1, int(qtd))]:
        x, y = c.centro()
        ferir(c, float(dano) * g.jogador.multiplicador_dano)
        # o raio: um rastro de luz bem comprido caindo do céu até o inimigo
        cena.criar("relâmpago", x, y + 160, componentes=[
            SpriteRenderer(imagem=RASTRO, camada=7, cor=(0.6, 0.85, 1.0, 1.0), aditivo=True, largura=70, altura=340,
                           receber_luz=False), Clarao(duracao=0.22)])
        cena.criar("clarão", x, y, componentes=[
            SpriteRenderer(imagem=CIRCULO, camada=7, cor=(0.7, 0.9, 1.0, 0.8), aditivo=True, largura=110, altura=110,
                           receber_luz=False), Clarao(duracao=0.18)])
        faiscas(cena, x, y, 14, cor=(0.6, 0.85, 1.0))
