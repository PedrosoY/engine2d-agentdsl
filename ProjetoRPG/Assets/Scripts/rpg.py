"""Cristais de Aurel — mini-RPG feito com o modo 3D da engine, num cenário pintado 2.5D.

Exploração: o chão é uma imagem montada com tiles de pixel art; casas, árvores, o castelo e os
personagens são imagens em pé (billboards) num espaço 3D, com sombras de verdade (volumes de sombra
no stencil) e um fundo pintado no horizonte. A câmera gira só um pouco, como num cenário de teatro.
Ao encostar num monstro começa uma batalha por turnos num palco do mesmo estilo, com o grupo de três
heróis. O que cada monstro faz no turno dele está em Assets/Agentes/monstros.agt (AgentDSL): o jogo
atualiza as crenças (vida, rodada, heroi_fraco...) e executa as ações que os planos escolhem
(atacar, magia, curar, chamar reforços, fugir...).

    python rodar.py ProjetoRPG            (ou pelo menu: python jogar.py)
"""
from __future__ import annotations

import argparse
import math
import os
import random
import sys
import time
from pathlib import Path

import numpy as np
import pygame

PROJETO = Path(__file__).resolve().parents[2]
ENGINE = PROJETO.parent
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

from agentdsl.interpretador import compilar  # noqa: E402
from agentdsl.semantica import ACOES_ENGINE, ATOMO, MODELO, NUM, TEXTO, Assinatura  # noqa: E402
from engine2d.tres_d.janela3d import Janela3D  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mapa import ARVORES_OUTONO, ARVORES_VERDES, Mapa, malhas_plano, montar_atlas, textura_campo  # noqa: E402

SONS = PROJETO / "Assets/Sons"
AGENTES = PROJETO / "Assets/Agentes/monstros.agt"
W, H = 1280, 720                       # tamanho da interface (esticada na tela cheia)

# tiles do tilemap (Kenney Tiny Dungeon)
TOME, LIA, IARA = 97, 84, 112
ANCIAO, ESTALAJADEIRA, MERCADOR = 100, 99, 111
BAU_FECHADO, BAU_ABERTO = 89, 90

VELOCIDADE = 4.6

# --------------------------------------------------------------------------------------------------
#  Regras: heróis, habilidades, itens
# --------------------------------------------------------------------------------------------------
HABILIDADES = {
    "Golpe Forte": {"mp": 3, "tipo": "fisico", "poder": 1.8, "alvo": "um", "desc": "um golpe 1,8x mais forte"},
    "Corte Giratório": {"mp": 7, "tipo": "fisico", "poder": 1.1, "alvo": "todos", "desc": "acerta todos os inimigos"},
    "Fogo": {"mp": 4, "tipo": "magia", "elemento": "fogo", "poder": 2.4, "alvo": "um", "desc": "bola de fogo"},
    "Nevasca": {"mp": 9, "tipo": "magia", "elemento": "gelo", "poder": 1.5, "alvo": "todos",
                "desc": "gelo em todos os inimigos"},
    "Flecha Dupla": {"mp": 3, "tipo": "fisico", "poder": 0.9, "golpes": 2, "alvo": "um", "desc": "duas flechas"},
    "Cura": {"mp": 5, "tipo": "cura", "poder": 2.8, "alvo": "aliado", "desc": "cura um aliado"},
    "Bênção": {"mp": 11, "tipo": "cura", "poder": 1.8, "alvo": "aliados", "desc": "cura todo o grupo"},
}
CRESCIMENTO = {  # vida, magia, ataque, defesa, poder mágico, agilidade por nível
    "Cavaleiro": (16, 2, 3, 2, 1, 1),
    "Maga": (9, 5, 1, 1, 3, 1),
    "Arqueira": (11, 3, 2, 1, 2, 2),
}
APRENDE = {"Cavaleiro": {4: "Corte Giratório"}, "Maga": {3: "Nevasca"}, "Arqueira": {4: "Bênção"}}
ITENS = {
    "Poção": {"preco": 15, "desc": "recupera 60 de vida", "alvo": "aliado"},
    "Éter": {"preco": 30, "desc": "recupera 20 de magia", "alvo": "aliado"},
    "Pena de Fênix": {"preco": 60, "desc": "levanta um aliado caído", "alvo": "caido"},
}
CORES = {"fogo": (1.0, 0.45, 0.12), "gelo": (0.35, 0.65, 1.0), "sombra": (0.6, 0.25, 1.0),
         "veneno": (0.35, 1.0, 0.3), "fisico": (1.0, 0.85, 0.6), "cura": (0.3, 1.0, 0.55)}
GRUPOS = [["lodo", "morcego", "rato"],                       # perto da vila
          ["aranha", "fantasma", "diabrete", "lodo"],        # campos
          ["ciclope", "armadura", "fantasma", "aranha"]]     # longe


class Heroi:
    eh_heroi = True

    def __init__(self, nome, classe, tile, hp, mp, atk, df, mag, agi, habilidades):
        self.nome, self.classe, self.tile = nome, classe, tile
        self.nivel, self.xp = 1, 0
        self.hp_max = self.hp = hp
        self.mp_max = self.mp = mp
        self.atk, self.df, self.mag, self.agi = atk, df, mag, agi
        self.habilidades = list(habilidades)
        self.tamanho = 1.0
        self.defendendo = False
        self.forca = 1.0
        self.flash = 0.0
        self.avanco = 0.0
        self.base = np.zeros(3)

    @property
    def vivo(self):
        return self.hp > 0

    def xp_proximo(self):
        return int(18 * self.nivel ** 1.6)

    def ganhar_xp(self, n) -> list[str]:
        msgs = []
        self.xp += n
        while self.xp >= self.xp_proximo():
            self.xp -= self.xp_proximo()
            self.nivel += 1
            g = CRESCIMENTO[self.classe]
            self.hp_max += g[0]
            self.mp_max += g[1]
            self.atk += g[2]
            self.df += g[3]
            self.mag += g[4]
            self.agi += g[5]
            if self.vivo:
                self.hp = min(self.hp_max, self.hp + g[0])
                self.mp = min(self.mp_max, self.mp + g[1])
            msgs.append(f"{self.nome} subiu para o nível {self.nivel}!")
            nova = APRENDE[self.classe].get(self.nivel)
            if nova:
                self.habilidades.append(nova)
                msgs.append(f"{self.nome} aprendeu {nova}!")
        return msgs


def grupo_inicial():
    return [Heroi("Tomé", "Cavaleiro", TOME, 62, 10, 12, 7, 3, 6, ["Golpe Forte"]),
            Heroi("Lia", "Maga", LIA, 38, 26, 5, 3, 13, 8, ["Fogo"]),
            Heroi("Iara", "Arqueira", IARA, 46, 18, 9, 4, 8, 11, ["Flecha Dupla", "Cura"])]


class Monstro:
    """Um monstro na batalha: os números vêm das crenças iniciais do modelo na AgentDSL."""
    eh_heroi = False

    def __init__(self, sistema, modelo):
        self.ag = sistema.criar_instancia(modelo)
        self.modelo = modelo

        def crenca(nome, n):
            achadas = self.ag.crencas_com(nome, n)
            return achadas[0][1] if achadas else None
        self.nome = str(crenca("nome", 1)[0])
        hp, atk, df, mag, agi = (float(v) for v in crenca("stats", 5))
        self.hp_max = self.hp = int(hp)
        self.atk, self.df, self.mag, self.agi = atk, df, mag, agi
        xp, ouro = crenca("premio", 2)
        self.xp, self.ouro = int(xp), int(ouro)
        self.tile = int(crenca("imagem", 1)[0])
        self.tamanho = float(crenca("tamanho", 1)[0])
        self.defendendo = False
        self.forca = 1.0
        self.flash = 0.0
        self.avanco = 0.0
        self.sumindo = -1.0          # >= 0: desaparecendo (morreu ou fugiu)
        self.fugiu = False
        self.base = np.zeros(3)

    @property
    def vivo(self):
        return self.hp > 0 and not self.fugiu


# --------------------------------------------------------------------------------------------------
#  Desenho da interface (pygame numa superfície 1280x720)
# --------------------------------------------------------------------------------------------------
_FONTES: dict = {}
_JANELAS: dict = {}


def fonte(tam, negrito=False):
    k = (tam, negrito)
    if k not in _FONTES:
        _FONTES[k] = pygame.font.SysFont("segoeui,trebuchetms,arial", tam, bold=negrito)
    return _FONTES[k]


def texto(sup, s, x, y, tam=20, cor=(255, 255, 255), negrito=False, ancora="topleft", sombra=True):
    f = fonte(tam, negrito)
    img = f.render(s, True, cor)
    r = img.get_rect(**{ancora: (int(x), int(y))})
    if sombra:
        sup.blit(f.render(s, True, (0, 0, 0)), r.move(2, 2))
    sup.blit(img, r)
    return r


def janela(sup, r, alfa=230):
    """Caixa azul com borda clara, o visual clássico das janelas de RPG."""
    r = pygame.Rect(r)
    k = (r.w, r.h, alfa)
    if k not in _JANELAS:
        s = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
        for i in range(r.h):
            t = i / max(1, r.h - 1)
            c = (int(48 - 30 * t), int(70 - 45 * t), int(165 - 85 * t), alfa)
            pygame.draw.line(s, c, (0, i), (r.w, i))
        mascara = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
        pygame.draw.rect(mascara, (255, 255, 255, 255), (0, 0, r.w, r.h), border_radius=10)
        s.blit(mascara, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        pygame.draw.rect(s, (230, 235, 255, 255), (0, 0, r.w, r.h), 3, border_radius=10)
        _JANELAS[k] = s
    sup.blit(_JANELAS[k], r)
    return r


def barra(sup, x, y, w, h, frac, cor, fundo=(20, 20, 30)):
    pygame.draw.rect(sup, fundo, (x, y, w, h), border_radius=3)
    if frac > 0:
        pygame.draw.rect(sup, cor, (x, y, max(2, int(w * min(1.0, frac))), h), border_radius=3)
    pygame.draw.rect(sup, (230, 230, 240), (x, y, w, h), 1, border_radius=3)


def cursor(sup, x, y):
    pygame.draw.polygon(sup, (255, 240, 120), [(x, y - 8), (x + 12, y), (x, y + 8)])


def seta_baixo(sup, x, y):
    pygame.draw.polygon(sup, (255, 240, 120), [(x - 10, y - 14), (x + 10, y - 14), (x, y)])
    pygame.draw.polygon(sup, (60, 40, 0), [(x - 10, y - 14), (x + 10, y - 14), (x, y)], 2)


CONFIRMA = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_z, pygame.K_SPACE)
VOLTA = (pygame.K_ESCAPE, pygame.K_x, pygame.K_BACKSPACE)
CIMA = (pygame.K_UP, pygame.K_w)
BAIXO = (pygame.K_DOWN, pygame.K_s)
ESQ = (pygame.K_LEFT, pygame.K_a)
DIR = (pygame.K_RIGHT, pygame.K_d)


# --------------------------------------------------------------------------------------------------
#  AgentDSL: catálogo das ações e percepções da batalha
# --------------------------------------------------------------------------------------------------
ACOES_DSL = {
    "atacar": Assinatura((ATOMO,), "ataque normal num alvo"),
    "golpe": Assinatura((NUM, ATOMO), "ataque físico multiplicado"),
    "magia": Assinatura((ATOMO, NUM, ATOMO), "magia de um elemento"),
    "curar": Assinatura((NUM,), "cura % da própria vida"),
    "curar_aliados": Assinatura((NUM,), "cura % da vida de todos os monstros"),
    "defender": Assinatura((), "reduz o dano pela metade"),
    "fortalecer": Assinatura((NUM,), "multiplica o ataque"),
    "chamar": Assinatura((MODELO, NUM), "chama monstros"),
    "fugir": Assinatura((), "foge da batalha"),
    "dizer": Assinatura((TEXTO,), "fala na tela"),
    "imprimir": ACOES_ENGINE["imprimir"],
}
# átomos que as ações aceitam (alvos e elementos): não são agentes, mas a semântica precisa conhecê-los
ALVOS_DSL = ("aleatorio", "fraco", "forte", "todos", "fogo", "gelo", "sombra", "veneno")
PERCEPCOES_DSL = {("meu_turno", 0): (), ("vida", 1): (NUM,), ("rodada", 1): (NUM,),
                  ("aliados", 1): (NUM,), ("heroi_fraco", 0): ()}


class AmbienteBatalha:
    """Recebe as ações escolhidas pelos planos; a batalha anima e aplica uma a uma."""

    def __init__(self):
        self.acoes: list[tuple] = []

    def executar(self, agente, nome, args):
        self.acoes.append((agente, nome, [a if isinstance(a, (int, float)) else str(a) for a in args]))


# --------------------------------------------------------------------------------------------------
#  Sons
# --------------------------------------------------------------------------------------------------
class Sons:
    def __init__(self, ligado=True):
        self.sons = {}
        if not ligado:
            return
        try:
            pygame.mixer.init()
            for arq in SONS.glob("*.ogg"):
                self.sons[arq.stem] = pygame.mixer.Sound(str(arq))
                self.sons[arq.stem].set_volume(0.45)
        except pygame.error:
            self.sons = {}

    def tocar(self, nome):
        s = self.sons.get(nome)
        if s is not None:
            s.play()


# --------------------------------------------------------------------------------------------------
#  Batalha por turnos
# --------------------------------------------------------------------------------------------------
class Batalha:
    COMANDOS = ["Atacar", "Habilidade", "Item", "Defender", "Fugir"]

    def __init__(self, jogo, modelos, chefe=False):
        self.jogo = jogo
        self.chefe = chefe
        self.herois = jogo.herois
        self.monstros: list[Monstro] = []
        for m in modelos:
            self._novo_monstro(m)
        for i, h in enumerate(self.herois):
            h.base = np.array([10.7 - 2.7 * i, 0.0, 6.6])     # a câmera olha para +z: x maior fica à esquerda
            h.defendendo, h.forca, h.avanco, h.flash = False, 1.0, 0.0, 0.0
        self.rodada = 0
        self.ordem: list = []
        self.estado = "intro"
        self.tempo_estado = 1.4
        self.ator = None
        self.menu = None
        self.fila: list = []            # passos da animação: [duração, função no começo]
        self.passo_t = 0.0
        self.popups: list = []          # [posição 3D, texto, cor, tempo]
        self.luzes: list = []           # clarões das magias
        self.aviso = ("Monstros à vista!" if not chefe else "O Capitão Chifrudo bloqueia o caminho!", 2.0)
        self.t = 0.0
        self.mortos: list[Monstro] = []
        self.resultado: list[str] = []
        jogo.sons.tocar("sfx_twoTone")

    # --- montagem -----------------------------------------------------------------------------------
    VAGAS = [(8.0, 11.0), (5.0, 11.8), (11.0, 11.8), (3.0, 10.6), (13.0, 10.6)]

    def _novo_monstro(self, modelo):
        vivos = [m for m in self.monstros if m.sumindo < 0]
        if len(vivos) >= 4:
            return None
        m = Monstro(self.jogo.dsl, modelo)
        ocupadas = {tuple(x.base[[0, 2]]) for x in vivos}
        for x, z in self.VAGAS:
            if (x, z) not in ocupadas:
                m.base = np.array([x, 0.0, z])
                break
        self.monstros.append(m)
        self.jogo.dsl.executar_ate_estabilizar()       # crenças iniciais
        return m

    def vivos(self, herois):
        lista = self.herois if herois else self.monstros
        return [c for c in lista if c.vivo]

    # --- laço ------------------------------------------------------------------------------------------
    def atualizar(self, dt, eventos):
        self.t += dt
        for c in self.herois + self.monstros:
            c.flash = max(0.0, c.flash - dt)
            alvo_av = getattr(c, "avanco_alvo", 0.0)
            c.avanco += (alvo_av - c.avanco) * min(1.0, dt * 12)
        for m in self.monstros:
            if m.sumindo >= 0:
                m.sumindo += dt
        self.monstros = [m for m in self.monstros if m.sumindo < 0.6]
        for p in self.popups:
            p[3] += dt
        self.popups = [p for p in self.popups if p[3] < 1.1]
        for luz in self.luzes:
            luz[3] -= dt
        self.luzes = [luz for luz in self.luzes if luz[3] > 0]
        if self.aviso and self.aviso[1] > 0:
            self.aviso = (self.aviso[0], self.aviso[1] - dt)

        if self.fila:
            self.passo_t -= dt
            if self.passo_t <= 0:
                self.fila.pop(0)
                if self.fila:
                    self.passo_t = self.fila[0][0]
                    self.fila[0][1]()
            return
        if self.estado == "intro":
            self.tempo_estado -= dt
            if self.tempo_estado <= 0:
                self._proximo()
        elif self.estado == "animando":
            self._proximo()
        elif self.estado == "menu":
            self._entrada_menu(eventos)
        elif self.estado in ("vitoria", "derrota", "fugiu"):
            for ev in eventos:
                if ev.type == pygame.KEYDOWN and ev.key in CONFIRMA + VOLTA and self.tempo_estado <= 0:
                    self.jogo.fim_batalha(self)
                    return
            self.tempo_estado -= dt

    def agendar(self, *passos):
        """Cada passo é (duração, função chamada quando o passo começa)."""
        vazio = not self.fila
        self.fila.extend([list(p) for p in passos])
        if vazio:
            self.passo_t = self.fila[0][0]
            self.fila[0][1]()

    # --- turnos --------------------------------------------------------------------------------------
    def _proximo(self):
        if not self.vivos(False):
            return self._vencer()
        if not self.vivos(True):
            return self._perder()
        while True:
            if not self.ordem:
                self.rodada += 1
                todos = self.vivos(True) + self.vivos(False)
                self.ordem = sorted(todos, key=lambda c: -c.agi * random.uniform(0.85, 1.15))
            c = self.ordem.pop(0)
            if c.vivo:
                break
        self.ator = c
        c.defendendo = False
        if c.eh_heroi:
            self.estado = "menu"
            self.menu = {"nivel": "comando", "cursor": 0, "acao": None, "alvos": [], "alvo": 0}
        else:
            self.estado = "animando"
            self._turno_monstro(c)

    def _turno_monstro(self, m):
        """Atualiza as percepções do agente, dispara +meu_turno e executa as ações escolhidas."""
        ag, dsl = m.ag, self.jogo.dsl
        for nome, valor in (("vida", int(100 * m.hp / m.hp_max)), ("rodada", self.rodada),
                            ("aliados", len(self.vivos(False)))):
            for _, antigo in ag.crencas_com(nome, 1):
                ag.remover(nome, antigo)
            ag.adicionar(nome, (valor,))
        fraco = any(h.hp < 0.35 * h.hp_max for h in self.vivos(True))
        if fraco:
            ag.adicionar("heroi_fraco")
        else:
            ag.remover("heroi_fraco")
        amb = self.jogo.ambiente
        amb.acoes.clear()
        ag.adicionar("meu_turno")
        dsl.executar_ate_estabilizar()
        ag.remover("meu_turno")
        dsl.executar_ate_estabilizar()
        acoes = [(nome, args) for a, nome, args in amb.acoes if a is ag]
        if not any(n not in ("dizer", "imprimir") for n, _ in acoes):
            acoes.append(("atacar", ["aleatorio"]))
        for nome, args in acoes:
            self._acao_monstro(m, nome, args)

    def _escolher_herois(self, alvo):
        vivos = self.vivos(True)
        if not vivos:
            return []
        if alvo == "todos":
            return vivos
        if alvo == "fraco":
            return [min(vivos, key=lambda h: h.hp / h.hp_max)]
        if alvo == "forte":
            return [max(vivos, key=lambda h: h.atk)]
        return [random.choice(vivos)]

    def _acao_monstro(self, m, nome, args):
        if nome == "dizer":
            self.agendar((1.2, lambda: self._avisar(args[0])))
        elif nome in ("atacar", "golpe"):
            poder = float(args[0]) if nome == "golpe" else 1.0
            alvo = args[-1]

            def comecar(m=m, poder=poder, alvo=alvo):
                alvos = self._escolher_herois(alvo)
                self._golpe_fisico(m, alvos, poder)
            self._investida(m, comecar)
        elif nome == "magia":
            elemento, poder, alvo = args[0], float(args[1]), args[2]

            def comecar(m=m, elemento=elemento, poder=poder, alvo=alvo):
                alvos = self._escolher_herois(alvo)
                self._magia(m, alvos, poder, elemento)
            self.agendar((0.9, lambda: self._avisar(f"{m.nome}: magia de {elemento}!", 0.9)), (0.7, comecar))
        elif nome == "curar":
            self.agendar((0.9, lambda: self._curar(m, [m], m.hp_max * float(args[0]) / 100)))
        elif nome == "curar_aliados":
            self.agendar((0.9, lambda: self._curar(m, self.vivos(False), None, float(args[0]))))
        elif nome == "defender":
            def defender():
                m.defendendo = True
                self.jogo.sons.tocar("sfx_shieldUp")
                self._popup(m, "defesa", (0.6, 0.8, 1.0))
            self.agendar((0.7, defender))
        elif nome == "fortalecer":
            def fortalecer():
                m.forca *= float(args[0])
                self._popup(m, "ATAQUE +", (1.0, 0.4, 0.3))
                self._luz(m.base + (0, 1.2, 0), (1.0, 0.2, 0.1), 0.8)
            self.agendar((0.8, fortalecer))
        elif nome == "chamar":
            def chamar():
                for _ in range(int(args[1])):
                    novo = self._novo_monstro(args[0])
                    if novo is not None:
                        novo.flash = 0.4
                        self._luz(novo.base + (0, 1, 0), (1.0, 0.6, 0.2), 0.6)
            self.agendar((0.9, chamar))
        elif nome == "fugir":
            def fugir():
                m.fugiu = True
                m.sumindo = 0.0
                self.jogo.sons.tocar("sfx_disappear")
            self.agendar((0.8, fugir))

    def _avisar(self, s, tempo=1.6):
        self.aviso = (s, tempo)

    def _investida(self, ator, golpe):
        def avancar():
            ator.avanco_alvo = 1.0

        def voltar():
            ator.avanco_alvo = 0.0
        self.agendar((0.25, avancar), (0.45, golpe), (0.25, voltar))

    # --- efeitos -----------------------------------------------------------------------------------
    def _popup(self, c, s, cor):
        self.popups.append([c.base + (random.uniform(-0.2, 0.2), 1.2 * c.tamanho + 0.2, 0), s, cor, 0.0])

    def _luz(self, pos, cor, dur):
        self.luzes.append([np.array(pos, float), cor, 6.0, dur, dur])

    def _ferir(self, alvo, dano, cor):
        if alvo.defendendo:
            dano *= 0.5
        dano = max(1, int(round(dano)))
        alvo.hp = max(0, alvo.hp - dano)
        alvo.flash = 0.25
        self._popup(alvo, str(dano), cor)
        if not alvo.vivo:
            if alvo.eh_heroi:
                self._avisar(f"{alvo.nome} caiu!")
            else:
                alvo.sumindo = 0.0
                self.mortos.append(alvo)
                self.jogo.sons.tocar("sfx_disappear")

    def _golpe_fisico(self, ator, alvos, poder, golpes=1):
        self.jogo.sons.tocar("sfx_bump")
        for alvo in alvos:
            for _ in range(golpes):
                if not alvo.vivo:
                    break
                dano = ator.atk * ator.forca * poder * random.uniform(0.9, 1.1) - alvo.df * 0.5
                critico = ator.eh_heroi and random.random() < 0.08
                if critico:
                    dano *= 1.6
                    self._avisar("Golpe crítico!", 0.8)
                self._ferir(alvo, dano, (1.0, 1.0, 0.85) if not critico else (1.0, 0.85, 0.2))
        if any(a.eh_heroi for a in alvos):
            self.jogo.sons.tocar("sfx_hurt")

    def _magia(self, ator, alvos, poder, elemento):
        cor = CORES.get(elemento, (1, 1, 1))
        self.jogo.sons.tocar("sfx_magic")
        for alvo in alvos:
            dano = ator.mag * poder * random.uniform(0.9, 1.1) - alvo.df * 0.25
            self._luz(alvo.base + (0, 1.0, 0), cor, 0.6)
            self._ferir(alvo, dano, cor)

    def _curar(self, ator, alvos, valor=None, pct=None):
        self.jogo.sons.tocar("sfx_gem")
        for alvo in alvos:
            v = valor if valor is not None else alvo.hp_max * pct / 100
            v = int(round(v))
            alvo.hp = min(alvo.hp_max, alvo.hp + v)
            self._popup(alvo, f"+{v}", CORES["cura"])
            self._luz(alvo.base + (0, 1.0, 0), CORES["cura"], 0.6)

    # --- menu dos heróis --------------------------------------------------------------------------
    def opcoes_menu(self):
        mn, h = self.menu, self.ator
        if mn["nivel"] == "comando":
            return [(c, True) for c in self.COMANDOS[:4]] + [("Fugir", not self.chefe)]
        if mn["nivel"] == "habilidade":
            return [(f"{n}  ({HABILIDADES[n]['mp']} MP)", h.mp >= HABILIDADES[n]["mp"]) for n in h.habilidades]
        if mn["nivel"] == "item":
            inv = self.jogo.itens
            return [(f"{n}  x{inv[n]}", inv[n] > 0) for n in ITENS]
        return []

    def _entrada_menu(self, eventos):
        mn = self.menu
        for ev in eventos:
            if ev.type != pygame.KEYDOWN:
                continue
            k = ev.key
            if mn["nivel"] == "alvo":
                n = len(mn["alvos"])
                if k in CIMA + ESQ:
                    mn["alvo"] = (mn["alvo"] - 1) % n
                    self.jogo.sons.tocar("sfx_select")
                elif k in BAIXO + DIR:
                    mn["alvo"] = (mn["alvo"] + 1) % n
                    self.jogo.sons.tocar("sfx_select")
                elif k in CONFIRMA:
                    self._executar_heroi(mn["acao"], [mn["alvos"][mn["alvo"]]])
                    return
                elif k in VOLTA:
                    mn["nivel"] = mn["volta"]
                continue
            opcoes = self.opcoes_menu()
            if k in CIMA:
                mn["cursor"] = (mn["cursor"] - 1) % len(opcoes)
                self.jogo.sons.tocar("sfx_select")
            elif k in BAIXO:
                mn["cursor"] = (mn["cursor"] + 1) % len(opcoes)
                self.jogo.sons.tocar("sfx_select")
            elif k in VOLTA and mn["nivel"] != "comando":
                mn["nivel"], mn["cursor"] = "comando", 0
            elif k in CONFIRMA:
                if not opcoes[mn["cursor"]][1]:
                    self.jogo.sons.tocar("sfx_bump")
                    continue
                self.jogo.sons.tocar("sfx_select")
                self._escolheu(mn["cursor"])
                return

    def _escolheu(self, i):
        mn, h = self.menu, self.ator
        if mn["nivel"] == "comando":
            cmd = self.COMANDOS[i]
            if cmd == "Atacar":
                self._pedir_alvo({"tipo": "atacar"}, "um", "comando")
            elif cmd == "Habilidade":
                mn["nivel"], mn["cursor"] = "habilidade", 0
            elif cmd == "Item":
                mn["nivel"], mn["cursor"] = "item", 0
            elif cmd == "Defender":
                self._executar_heroi({"tipo": "defender"}, [])
            else:
                self._executar_heroi({"tipo": "fugir"}, [])
        elif mn["nivel"] == "habilidade":
            nome = h.habilidades[i]
            self._pedir_alvo({"tipo": "hab", "nome": nome}, HABILIDADES[nome]["alvo"], "habilidade")
        elif mn["nivel"] == "item":
            nome = list(ITENS)[i]
            self._pedir_alvo({"tipo": "item", "nome": nome}, ITENS[nome]["alvo"], "item")

    def _pedir_alvo(self, acao, tipo, volta):
        mn = self.menu
        if tipo in ("todos", "aliados"):
            alvos = self.vivos(False) if tipo == "todos" else self.vivos(True)
            self._executar_heroi(acao, alvos)
            return
        if tipo == "um":
            alvos = sorted(self.vivos(False), key=lambda m: -m.base[0])      # da esquerda para a direita
        elif tipo == "caido":
            alvos = [h for h in self.herois if not h.vivo]
        else:
            alvos = self.vivos(True)
        if not alvos:
            self._avisar("Ninguém para escolher.", 1.0)
            return
        mn.update(nivel="alvo", acao=acao, alvos=alvos, alvo=0, volta=volta)

    def _executar_heroi(self, acao, alvos):
        h = self.ator
        self.estado = "animando"
        self.menu = None
        t = acao["tipo"]
        if t == "atacar":
            self._investida(h, lambda: self._golpe_fisico(h, alvos, 1.0))
        elif t == "defender":
            def defender():
                h.defendendo = True
                self.jogo.sons.tocar("sfx_shieldUp")
                self._popup(h, "defesa", (0.6, 0.8, 1.0))
            self.agendar((0.6, defender))
        elif t == "fugir":
            def fugir():
                if random.random() < 0.65:
                    self.estado = "fugiu"
                    self.tempo_estado = 0.4
                    self._avisar("O grupo fugiu!", 3)
                    self.fila.clear()
                else:
                    self._avisar("Não deu para fugir!", 1.2)
            self.agendar((0.8, fugir))
        elif t == "hab":
            hab = HABILIDADES[acao["nome"]]
            h.mp -= hab["mp"]
            self._avisar(f"{h.nome}: {acao['nome']}!", 1.0)
            if hab["tipo"] == "fisico":
                self._investida(h, lambda: self._golpe_fisico(h, alvos, hab["poder"], hab.get("golpes", 1)))
            elif hab["tipo"] == "magia":
                self.agendar((0.5, lambda: self._luz(h.base + (0, 1.2, 0), CORES[hab["elemento"]], 0.5)),
                             (0.7, lambda: self._magia(h, alvos, hab["poder"], hab["elemento"])))
            else:
                self.agendar((0.5, lambda: None),
                             (0.7, lambda: self._curar(h, alvos, h.mag * hab["poder"] + 8)))
        elif t == "item":
            nome = acao["nome"]
            self.jogo.itens[nome] -= 1
            self._avisar(f"{h.nome} usa {nome}.", 1.0)

            def usar():
                a = alvos[0]
                if nome == "Poção":
                    self._curar(h, [a], 60)
                elif nome == "Éter":
                    a.mp = min(a.mp_max, a.mp + 20)
                    self._popup(a, "+20 MP", (0.5, 0.7, 1.0))
                    self.jogo.sons.tocar("sfx_gem")
                else:
                    a.hp = a.hp_max // 2
                    self._popup(a, "de pé!", CORES["cura"])
                    self._luz(a.base + (0, 1, 0), (1, 0.9, 0.5), 0.8)
                    self.jogo.sons.tocar("sfx_gem")
            self.agendar((0.5, lambda: None), (0.7, usar))

    # --- fim ---------------------------------------------------------------------------------------
    def _vencer(self):
        self.estado = "vitoria"
        self.tempo_estado = 0.6
        xp = sum(m.xp for m in self.mortos)
        ouro = sum(m.ouro for m in self.mortos)
        self.jogo.ouro += ouro
        self.resultado = [f"Vitória!  +{xp} de experiência  ·  +{ouro} de ouro"] if self.mortos else \
            ["Os monstros fugiram."]
        for h in self.herois:
            if h.vivo:
                self.resultado += h.ganhar_xp(xp)
        self.jogo.sons.tocar("sfx_coin")

    def _perder(self):
        self.estado = "derrota"
        self.tempo_estado = 1.0
        self.resultado = ["O grupo foi derrotado..."]
        self.jogo.sons.tocar("sfx_lose")

    def encerrar(self):
        for m in self.monstros + self.mortos:
            self.jogo.dsl.remover_instancia(m.ag)

    # --- desenho -----------------------------------------------------------------------------------
    def billboards(self):
        """(combatente, posição, largura, altura, espelhar, cor) de cada um no palco."""
        itens = []
        for c in self.herois + self.monstros:
            alvo_dir = np.array([0, 0, 1.0]) if c.eh_heroi else np.array([0, 0, -1.0])
            p = c.base + alvo_dir * 1.4 * c.avanco
            esc = c.tamanho
            k = (1.0, 1.0, 1.0)
            if c.flash > 0:
                k = (2.5, 2.5, 2.5) if int(c.flash * 20) % 2 == 0 else (1.0, 0.6, 0.6)
            if not c.vivo and c.eh_heroi:
                k = (0.45, 0.45, 0.55)
                esc *= 0.85
            if not c.eh_heroi and c.sumindo >= 0:
                esc *= max(0.0, 1 - c.sumindo / 0.6)
                k = (1.5, 1.5, 1.5)
            if self.estado == "menu" and c is self.ator:
                p = p + (0, 0.12 * abs(math.sin(self.t * 5)), 0)
            itens.append((c, p, esc * 1.25, esc * 1.25, not c.eh_heroi, k))
        return itens

    def desenhar_ui(self, sup, projetar):
        # números de dano subindo
        for p, s, cor, t in self.popups:
            x, y = projetar(p + (0, 0.7 * t, 0))
            if x is None:
                continue
            c = tuple(int(255 * min(1.0, v)) for v in cor)
            texto(sup, s, x, y, 30, c, True, "center")
        # nomes e vida dos monstros
        for m in self.monstros:
            if not m.vivo:
                continue
            x, y = projetar(m.base + (0, 1.15 * m.tamanho + 0.25, 0))
            if x is None:
                continue
            barra(sup, x - 40, y - 4, 80, 7, m.hp / m.hp_max, (220, 70, 60))
        # aviso no alto
        if self.aviso and self.aviso[1] > 0:
            r = janela(sup, (W // 2 - 330, 18, 660, 56), 210)
            texto(sup, self.aviso[0], r.centerx, r.centery, 24, (255, 255, 255), True, "center")
        # grupo
        r = janela(sup, (520, 520, 740, 182))
        for i, h in enumerate(self.herois):
            y = r.y + 18 + i * 54
            ativo = self.ator is h and self.estado == "menu"
            if ativo:
                cursor(sup, r.x + 14, y + 14)
            cor = (255, 255, 255) if h.vivo else (150, 150, 160)
            texto(sup, h.nome, r.x + 34, y, 24, (255, 240, 140) if ativo else cor, True)
            texto(sup, f"Nv {h.nivel}", r.x + 130, y + 4, 18, (200, 210, 240))
            texto(sup, f"{h.hp}/{h.hp_max}", r.x + 300, y, 22, cor, ancora="topright")
            barra(sup, r.x + 315, y + 9, 190, 12, h.hp / h.hp_max,
                  (90, 220, 110) if h.hp > 0.35 * h.hp_max else (240, 170, 60))
            texto(sup, f"MP {h.mp}", r.x + 530, y, 22, (170, 200, 255))
            barra(sup, r.x + 615, y + 9, 100, 12, h.mp / max(1, h.mp_max), (90, 140, 255))
            if h.defendendo:
                texto(sup, "defendendo", r.x + 34, y + 27, 14, (160, 200, 255))
        # comandos
        r2 = janela(sup, (20, 520, 480, 182))
        if self.estado == "menu":
            mn = self.menu
            if mn["nivel"] == "alvo":
                alvo = mn["alvos"][mn["alvo"]]
                texto(sup, "Escolha o alvo", r2.x + 24, r2.y + 16, 20, (200, 210, 240))
                texto(sup, alvo.nome, r2.x + 24, r2.y + 50, 28, (255, 240, 140), True)
                texto(sup, f"vida {alvo.hp}/{alvo.hp_max}", r2.x + 24, r2.y + 92, 20)
                texto(sup, "setas trocam   Enter confirma   Esc volta", r2.x + 24, r2.y + 138, 16, (180, 190, 220))
                x, y = projetar(alvo.base + (0, 1.15 * alvo.tamanho + 0.55 + 0.1 * math.sin(self.t * 6), 0))
                if x is not None:
                    seta_baixo(sup, x, y)
            else:
                ops = self.opcoes_menu()
                titulo = {"comando": self.ator.nome, "habilidade": "Habilidades", "item": "Itens"}[mn["nivel"]]
                texto(sup, titulo, r2.x + 24, r2.y + 10, 18, (200, 210, 240), True)
                inicio = max(0, mn["cursor"] - 3)
                for j, (s, ok) in enumerate(ops[inicio:inicio + 5]):
                    k = inicio + j
                    yy = r2.y + 36 + j * 28
                    if k == mn["cursor"]:
                        cursor(sup, r2.x + 22, yy + 13)
                    texto(sup, s, r2.x + 44, yy, 22, (255, 255, 255) if ok else (120, 125, 145))
                desc = ""
                if mn["nivel"] == "habilidade" and ops:
                    desc = HABILIDADES[self.ator.habilidades[mn["cursor"]]]["desc"]
                elif mn["nivel"] == "item":
                    desc = ITENS[list(ITENS)[mn["cursor"]]]["desc"]
                if desc:
                    texto(sup, desc, r2.right - 16, r2.y + 12, 15, (180, 200, 240), ancora="topright")
        elif self.estado in ("vitoria", "derrota", "fugiu"):
            linhas = self.resultado if self.estado != "fugiu" else ["O grupo fugiu da batalha."]
            for j, s in enumerate(linhas[:5]):
                texto(sup, s, r2.x + 22, r2.y + 14 + j * 30, 20 if j else 22, (255, 240, 140) if j == 0 else
                      (255, 255, 255), j == 0)
            if self.tempo_estado <= 0:
                texto(sup, "Enter: continuar", r2.right - 16, r2.bottom - 30, 16, (180, 190, 220), ancora="topright")
        else:
            nome = self.ator.nome if self.ator is not None else ""
            texto(sup, f"Rodada {max(1, self.rodada)}", r2.x + 24, r2.y + 16, 20, (200, 210, 240))
            if nome:
                texto(sup, f"vez de {nome}", r2.x + 24, r2.y + 50, 24, (255, 255, 255), True)


# --------------------------------------------------------------------------------------------------
#  O jogo: título, exploração, diálogos, loja, pousada, batalhas e final
# --------------------------------------------------------------------------------------------------
class NPC:
    def __init__(self, nome, tile, pos, falas, tipo="falar"):
        self.nome, self.tile, self.pos, self.falas, self.tipo = nome, tile, np.array(pos, float), falas, tipo


class Andante:
    """Alguém que anda no chão do mapa (y = 0), batendo nos tiles bloqueados."""

    def __init__(self, mapa, x, z, tile, voa=False):
        self.mapa = mapa
        self.p = np.array([x, 0.0, z])
        self.inicio = self.p.copy()
        self.tile = tile
        self.voa = voa
        self.espelhar = False

    def mover(self, dx, dz) -> bool:
        livre = True
        for eixo, d in ((0, dx), (2, dz)):
            if not d:
                continue
            novo = self.p.copy()
            novo[eixo] += d
            if self.mapa.bloqueado(novo[0], novo[2]):
                livre = False
            else:
                self.p = novo
        return livre


class Jogo:
    YAW_MAX = 30.0                       # a câmera só gira um pouco: o cenário é pintado de frente

    def __init__(self, visivel=True, tela_cheia=True, som=True, semente=7):
        self.janela = Janela3D(W, H, titulo="Cristais de Aurel", visivel=visivel, vsync=visivel,
                               tela_cheia=tela_cheia)
        self.r = self.janela.renderizador
        self.cam = self.janela.camera
        self.atlas = montar_atlas()
        self.r.textura_billboards = self.atlas.textura
        self.sons = Sons(som and visivel)
        self.ambiente = AmbienteBatalha()
        self.dsl = compilar(AGENTES.read_text(encoding="utf-8"), ambiente=self.ambiente, acoes=ACOES_DSL,
                            percepcoes=PERCEPCOES_DSL, alvos=ALVOS_DSL, arquivo=str(AGENTES))
        self.dsl.iniciar()
        self.rng = random.Random(semente)
        self.tiles = {}                  # imagem de cada monstro, lida da crença imagem(N) do modelo
        for modelo in self.dsl.modelos:
            ag = self.dsl.criar_instancia(modelo)
            self.tiles[modelo] = int(ag.crencas_com("imagem", 1)[0][1][0])
            self.dsl.remover_instancia(ag)

        self.mapa = Mapa(semente=semente)
        self._cena_mapa = (self.mapa.malhas_chao(), self.mapa.textura_chao())
        self._palcos: dict = {}
        self._montar_mapa()
        self._usar_cena(*self._cena_mapa)
        self.estado = "titulo"
        self.t = 0.0
        self.fade = 0.0                 # 1 = tela branca (transição para a batalha)
        self.novo_jogo()

    def uv(self, nome):
        return self.atlas.uv[nome]

    def _usar_cena(self, malhas, textura):
        self.r.malhas, self.r._aabb_malhas = malhas, None
        self.r.textura_mundo = textura
        self.r.caixas_sombra = np.zeros((0, 6), np.float32)
        self.r.definir_objetos(np.zeros((0, 3)), np.zeros((0, 3)))

    # --- montagem do mapa ----------------------------------------------------------------------------
    def _montar_mapa(self):
        m = self.mapa
        self.vila = np.array([m.vila[0], 0.0, m.vila[1]])
        self.inicio = np.array([15.5, 0.0, 38.6])
        px, pz = m.portas["pousada"]
        lx, lz = m.portas["loja"]
        self.npcs = [
            NPC("Ancião Bento", ANCIAO, (13.0, 0, 36.3), [
                "Ancião Bento: Ah, vocês chegaram! Ouçam com atenção.",
                "Os Cristais de Aurel mantêm a nossa terra em paz. O Capitão Chifrudo",
                "roubou o maior deles e se trancou no castelo, lá no norte, no fim da estrada.",
                "Desde então os monstros ficaram agitados... e quanto mais ao norte, mais fortes.",
                "Descansem na pousada da Rosa e comprem poções com o Teo antes de ir.",
                "Boa sorte, meus jovens!"]),
            NPC("Rosa, da pousada", ESTALAJADEIRA, (px, 0, pz), ["pousada"], "pousada"),
            NPC("Teo, o mercador", MERCADOR, (lx, 0, lz), ["loja"], "loja"),
        ]
        rng = random.Random(3)
        candidatos = [np.array([x, 0.0, z]) for x, z in m.livres]
        longe = [p for p in candidatos if np.linalg.norm(p - self.vila) > 12]
        rng.shuffle(longe)
        self.baus_pos = longe[:6]
        self.premios_bau = [("ouro", 40), ("Poção", 2), ("Éter", 1), ("ouro", 70), ("Pena de Fênix", 1), ("Poção", 3)]
        self.chefe_pos = np.array([m.portao[0], 0.0, m.portao[1] + 0.6])
        self.lugares_monstro = [p for p in longe[6:] if np.linalg.norm(p - self.vila) > 14]
        # fundo pintado: painéis grandes atrás do mapa (norte, e um pouco dos lados)
        self.fundo = []
        for i, nome in enumerate(["fundo_floresta", "fundo_castelo", "fundo_arvores", "fundo_floresta"]):
            self.fundo.append((nome, np.array([-12.0 + i * 28, -11.0, -3.0]), 30.0, 30.0))

    def _palco(self, tipo):
        """Palco da batalha: chão de grama, árvores nas laterais e um fundo pintado atrás dos monstros."""
        if tipo not in self._palcos:
            malhas = malhas_plano(16, 16, 8, uv_escala=16)
            textura = textura_campo(semente=len(self._palcos) + 1, outono=(tipo == 2))
            rng = random.Random(tipo)
            objs = []
            for x, z in [(0.5, 12), (1.2, 7), (15.2, 12.5), (14.6, 7.5), (2.5, 15), (13.5, 15.5), (0.8, 3)]:
                tile = rng.choice(ARVORES_OUTONO if tipo == 2 else ARVORES_VERDES)
                s = rng.uniform(1.6, 2.3)
                objs.append((f"t{tile}", np.array([x, 0.0, z]), s, s))
            fundo = {0: "fundo_floresta", 1: "fundo_arvores", 2: "fundo_arvores", 3: "fundo_castelo"}[tipo]
            for dx in (-20, 8, 36):
                objs.append((fundo, np.array([dx, -11.0, 34.0]), 28.5, 30.0))
            self._palcos[tipo] = (malhas, textura, objs)
        return self._palcos[tipo]

    def novo_jogo(self):
        self.herois = grupo_inicial()
        self.ouro = 50
        self.itens = {"Poção": 3, "Éter": 1, "Pena de Fênix": 1}
        self.baus = [[p, False] for p in self.baus_pos]
        self.jogador = Andante(self.mapa, self.inicio[0], self.inicio[2], TOME)
        self.trilha = [self.jogador.p.copy()] * 40
        self.monstros_mapa = []
        for p in self.lugares_monstro[:20]:
            self._por_monstro(p)
        for dx in (-3.0, 3.0):                         # guardas na frente do castelo
            self._por_monstro(self.chefe_pos + (dx, 0, 3.0), nivel=2)
        self.chefe_vivo = True
        self.batalha = None
        self.dialogo = None
        self.mensagem = ("Fale com o Ancião Bento (Enter) para saber o que aconteceu.", 6.0)
        self.yaw_alvo = 0.0
        self.cam.yaw, self.cam.pitch, self.cam.distancia = 0.0, 22.0, 12.0
        self.cam.alvo = self.jogador.p + (0, 1, 0)
        self.imune = 2.0
        self.tempo_jogo = 0.0
        self.reaparecer = []

    def _por_monstro(self, p, nivel=None):
        nivel = self.mapa.regiao(p[0], p[2]) if nivel is None else nivel
        modelo = self.rng.choice(GRUPOS[nivel])
        voa = modelo in ("morcego", "fantasma")
        c = Andante(self.mapa, p[0], p[2], self.tiles[modelo], voa)
        c.modelo, c.nivel = modelo, nivel
        c.dir = self.rng.uniform(0, 2 * math.pi)
        c.troca = self.rng.uniform(1, 3)
        self.monstros_mapa.append(c)

    # --- laço ---------------------------------------------------------------------------------------
    def atualizar(self, dt, eventos, teclas):
        self.t += dt
        self.fade = max(0.0, self.fade - dt * 1.6)
        if self.estado in ("titulo", "final"):
            # vista da vila (título) ou do castelo (final), balançando devagar
            alvo = np.array([22.0, 0.0, 30.0]) if self.estado == "titulo" else self.chefe_pos
            self.cam.alvo = alvo + (0, 2.0, 0)
            self.cam.distancia, self.cam.pitch = 24.0, 24.0
            self.cam.yaw = 18.0 * math.sin(self.t * 0.2)
            for ev in eventos:
                if ev.type == pygame.KEYDOWN and ev.key in CONFIRMA:
                    if self.estado == "titulo":
                        self.sons.tocar("sfx_select")
                        self.novo_jogo()
                        self.estado = "explorar"
                        self.fade = 0.8
                    elif self.t > 2:
                        self.estado = "titulo"
            return
        if self.estado == "batalha":
            self._camera_batalha(dt)
            self.batalha.atualizar(dt, eventos)
            return
        if self.estado == "pausa":
            for ev in eventos:
                if ev.type == pygame.KEYDOWN:
                    if ev.key in (pygame.K_ESCAPE, pygame.K_TAB) or ev.key in CONFIRMA:
                        self.estado = "explorar"
                    elif ev.key == pygame.K_q:
                        self.estado = "titulo"
            return
        if self.dialogo is not None:
            self._entrada_dialogo(eventos)
        else:
            self._explorar(dt, eventos, teclas)
        self._camera_exploracao(dt, eventos)

    def _camera_exploracao(self, dt, eventos):
        cam = self.cam
        for ev in eventos:
            if ev.type == pygame.KEYDOWN and self.dialogo is None:
                if ev.key == pygame.K_q:
                    self.yaw_alvo = min(self.YAW_MAX, self.yaw_alvo + 15)
                elif ev.key == pygame.K_e:
                    self.yaw_alvo = max(-self.YAW_MAX, self.yaw_alvo - 15)
            elif ev.type == pygame.MOUSEWHEEL:
                cam.distancia = float(np.clip(cam.distancia * (0.9 ** ev.y), 7, 22))
            elif ev.type == pygame.MOUSEMOTION and ev.buttons[2]:
                self.yaw_alvo = float(np.clip(self.yaw_alvo - ev.rel[0] * 0.2, -self.YAW_MAX, self.YAW_MAX))
                cam.pitch = float(np.clip(cam.pitch + ev.rel[1] * 0.2, 18, 55))
        cam.yaw += (self.yaw_alvo - cam.yaw) * min(1.0, dt * 6)
        cam.alvo += (self.jogador.p + (0, 1.0, 0) - cam.alvo) * min(1.0, dt * 6)

    def _camera_batalha(self, dt):
        cam = self.cam
        cam.alvo = np.array([8.0, 0.4, 9.0])
        cam.distancia, cam.pitch = 13.0, 17.0
        cam.yaw = 180.0 + 14.0 * math.sin(self.t * 0.25)

    def _explorar(self, dt, eventos, teclas):
        j = self.jogador
        self.tempo_jogo += dt
        self.imune -= dt
        if self.mensagem and self.mensagem[1] > 0:
            self.mensagem = (self.mensagem[0], self.mensagem[1] - dt)
        frente, direita = self.cam.frente_plana(), self.cam.direita()
        ix = (teclas[pygame.K_d] or teclas[pygame.K_RIGHT]) - (teclas[pygame.K_a] or teclas[pygame.K_LEFT])
        iz = (teclas[pygame.K_w] or teclas[pygame.K_UP]) - (teclas[pygame.K_s] or teclas[pygame.K_DOWN])
        mov = direita * ix + frente * iz
        n = np.linalg.norm(mov)
        if n > 0:
            mov = mov / n * VELOCIDADE * dt
            if ix:
                j.espelhar = ix < 0
            j.mover(mov[0], mov[2])
        for ev in eventos:
            if ev.type != pygame.KEYDOWN:
                continue
            if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_f, pygame.K_z, pygame.K_SPACE):
                self._interagir()
            elif ev.key in (pygame.K_ESCAPE, pygame.K_TAB):
                self.estado = "pausa"
        if np.linalg.norm(j.p - self.trilha[-1]) > 0.12:
            self.trilha.append(j.p.copy())
            self.trilha = self.trilha[-40:]

        # monstros andando pelo mapa
        for m in self.monstros_mapa:
            m.troca -= dt
            if m.troca < 0:
                m.dir, m.troca = self.rng.uniform(0, 2 * math.pi), self.rng.uniform(1.5, 3.5)
            perto = np.linalg.norm(m.p - j.p) < 6 and self.imune <= 0
            if perto:                                    # vê o grupo e vem atrás
                d = j.p - m.p
                m.dir = math.atan2(d[2], d[0])
            v = (2.1 if perto else 1.2) * (1.3 if m.voa else 1.0)
            dx, dz = math.cos(m.dir) * v * dt, math.sin(m.dir) * v * dt
            alvo = m.p + (dx * 12, 0, dz * 12)
            if np.linalg.norm(alvo - self.vila) < 9:     # monstros não entram na vila
                m.dir += math.pi
                continue
            if not m.mover(dx, dz):
                m.dir += math.pi / 2
            m.espelhar = math.cos(m.dir) * direita[0] + math.sin(m.dir) * direita[2] < 0
            if np.linalg.norm(m.p - j.p) < 0.85 and self.imune <= 0:
                self._comecar_batalha(m)
                return
        for item in list(self.reaparecer):
            item[0] -= dt
            if item[0] <= 0:
                self.reaparecer.remove(item)
                p = self.rng.choice(self.lugares_monstro)
                if np.linalg.norm(p - j.p) > 12:
                    self._por_monstro(p)
        if self.chefe_vivo and np.linalg.norm(self.chefe_pos - j.p) < 1.4 and self.imune <= 0:
            self.dialogo = {"linhas": ["Capitão Chifrudo: Então vocês vieram até o meu castelo...",
                                       "O cristal é MEU! Saiam do meu caminho!"],
                            "i": 0, "depois": "chefe"}

    def _interagir(self):
        j = self.jogador
        perto = sorted((np.linalg.norm(n.pos - j.p), i) for i, n in enumerate(self.npcs))
        if perto and perto[0][0] < 1.8:                  # fala com quem está mais perto
            npc = self.npcs[perto[0][1]]
            self.sons.tocar("sfx_select")
            if npc.tipo == "falar":
                self.dialogo = {"linhas": list(npc.falas), "i": 0}
            elif npc.tipo == "pousada":
                self.dialogo = {"linhas": ["Rosa: Bem-vindos à pousada! Uma noite custa 10 de ouro."],
                                "i": 0, "escolha": ["Descansar (10 de ouro)", "Agora não"], "cursor": 0,
                                "depois": "pousada"}
            else:
                self.dialogo = {"linhas": ["Teo: Dê uma olhada! (Enter compra, Esc sai)"], "i": 0,
                                "escolha": [f"{n} — {ITENS[n]['preco']} de ouro" for n in ITENS] + ["Sair"],
                                "cursor": 0, "depois": "loja"}
            return
        for k, bau in enumerate(self.baus):
            if not bau[1] and np.linalg.norm(bau[0] - j.p) < 1.5:
                bau[1] = True
                tipo, n = self.premios_bau[k % len(self.premios_bau)]
                if tipo == "ouro":
                    self.ouro += n
                    self.mensagem = (f"Baú: {n} de ouro!", 2.5)
                else:
                    self.itens[tipo] += n
                    self.mensagem = (f"Baú: {n}x {tipo}!", 2.5)
                self.sons.tocar("sfx_coin")
                return

    def _entrada_dialogo(self, eventos):
        d = self.dialogo
        for ev in eventos:
            if ev.type != pygame.KEYDOWN:
                continue
            if "escolha" in d:
                if ev.key in CIMA:
                    d["cursor"] = (d["cursor"] - 1) % len(d["escolha"])
                elif ev.key in BAIXO:
                    d["cursor"] = (d["cursor"] + 1) % len(d["escolha"])
                elif ev.key in VOLTA:
                    self.dialogo = None
                elif ev.key in CONFIRMA:
                    self._escolha(d)
                return
            if ev.key in CONFIRMA + VOLTA:
                d["i"] += 1
                if d["i"] >= len(d["linhas"]):
                    self.dialogo = None
                    if d.get("depois") == "chefe":
                        self._comecar_batalha(None, chefe=True)
                return

    def _escolha(self, d):
        c = d["cursor"]
        if d["depois"] == "pousada":
            if c == 0:
                if self.ouro >= 10:
                    self.ouro -= 10
                    for h in self.herois:
                        h.hp, h.mp = h.hp_max, h.mp_max
                    self.dialogo = {"linhas": ["Rosa: Durmam bem! (vida e magia de todos recuperadas)"], "i": 0}
                    self.sons.tocar("sfx_gem")
                else:
                    self.dialogo = {"linhas": ["Rosa: Hmm, falta ouro... Volte quando tiver 10."], "i": 0}
            else:
                self.dialogo = None
        elif d["depois"] == "loja":
            nomes = list(ITENS)
            if c >= len(nomes):
                self.dialogo = None
                return
            nome = nomes[c]
            if self.ouro >= ITENS[nome]["preco"]:
                self.ouro -= ITENS[nome]["preco"]
                self.itens[nome] += 1
                d["linhas"] = [f"Teo: Mais um {nome}! Você tem {self.itens[nome]}. Ouro: {self.ouro}."]
                self.sons.tocar("sfx_coin")
            else:
                d["linhas"] = ["Teo: Ouro insuficiente, amigo."]
                self.sons.tocar("sfx_bump")

    # --- batalhas -----------------------------------------------------------------------------------
    def _comecar_batalha(self, monstro_mapa, chefe=False):
        if chefe:
            modelos = ["capitao", "diabrete"]
            tipo = 3
        else:
            nivel = monstro_mapa.nivel
            extra = self.rng.randint(0, 2 if nivel < 2 else 1)
            modelos = [monstro_mapa.modelo] + [self.rng.choice(GRUPOS[nivel]) for _ in range(extra)]
            tipo = nivel
        self.monstro_atual = monstro_mapa
        malhas, textura, objs = self._palco(tipo)
        self._usar_cena(malhas, textura)
        self.palco_objetos = objs
        self.batalha = Batalha(self, modelos, chefe)
        self.estado = "batalha"
        self.fade = 1.0
        self.t = 0.0

    def fim_batalha(self, b):
        b.encerrar()
        self._usar_cena(*self._cena_mapa)
        self.batalha = None
        self.fade = 0.7
        self.imune = 2.5
        if b.estado == "derrota":
            for h in self.herois:
                h.hp, h.mp = h.hp_max, h.mp_max
            self.ouro //= 2
            self.jogador.p = self.inicio.copy()
            self.trilha = [self.jogador.p.copy()] * 40
            self.cam.alvo = self.jogador.p + (0, 1, 0)
            self.mensagem = ("Vocês acordaram na vila... e perderam metade do ouro.", 4.0)
            self.estado = "explorar"
            return
        for h in self.herois:            # quem caiu levanta com 1 de vida
            h.hp = max(1, h.hp)
            h.defendendo = False
        if b.estado == "vitoria":
            if b.chefe:
                self.chefe_vivo = False
                self.estado = "final"
                self.t = 0.0
                return
            if self.monstro_atual in self.monstros_mapa:
                self.monstros_mapa.remove(self.monstro_atual)
                self.reaparecer.append([60.0])
        self.estado = "explorar"

    # --- desenho ------------------------------------------------------------------------------------
    def projetar(self, p):
        v = self.cam.view_proj() @ np.array([p[0], p[1], p[2], 1.0])
        if v[3] <= 0.05:
            return None, None
        return (v[0] / v[3] + 1) / 2 * W, (1 - (v[1] / v[3] + 1) / 2) * H

    def desenhar(self, apresentar=True):
        r = self.r
        r.sol = {"direcao": (-0.45, 0.8, 0.55), "cor": (1.0, 0.95, 0.85), "sombras": True}
        r.ambiente = (0.48, 0.50, 0.62)
        r.cor_ceu = (0.84, 0.92, 0.96)
        r.neblina = (60.0, 140.0)
        r.luzes = []
        bb = []                          # (posição, largura, altura, nome no atlas, espelhar, cor)
        sombras = []                     # caixas (mínimo, máximo) que fazem sombra neste quadro
        if self.estado == "batalha":
            b = self.batalha
            for c, p, w, h, esp, cor in b.billboards():
                bb.append((p, w, h, f"d{c.tile}", esp, cor))
                if c.vivo:
                    sombras.append((p - (0.25, 0, 0.25), p + (0.25, 0.9 * c.tamanho, 0.25)))
            for nome, p, w, h in self.palco_objetos:
                bb.append((p, w, h, nome, False, (1, 1, 1)))
                if nome.startswith("t"):
                    sombras.append((p - (0.3, 0, 0.3), p + (0.3, h * 0.85, 0.3)))
            # clarões das magias: luzes pontuais que se apagam em alguns décimos de segundo
            r.luzes = [{"pos": tuple(lp), "cor": tuple(c * (t / d) * 2.2 for c in lc), "raio": raio,
                        "sombras": False} for lp, lc, raio, t, d in b.luzes]
        else:
            for nome, p, w, h in self.fundo:
                bb.append((p, w, h, nome, False, (1, 1, 1)))
            for o in self.mapa.objetos:
                p = np.array([o.x, 0.0, o.z])
                bb.append((p, o.largura, o.altura, o.sprite, False, (1, 1, 1)))
                if o.sombra:
                    hx, hy, hz = o.sombra
                    sombras.append((p - (hx, 0, hz), p + (hx, hy, hz)))
            if self.estado not in ("titulo", "final"):
                j = self.jogador
                seguidores = [self.trilha[max(0, len(self.trilha) - 1 - k)] for k in (14, 28)]
                piscar = self.imune > 0 and int(self.t * 10) % 2
                for p, h in zip([j.p] + seguidores, self.herois):
                    bb.append((p, 1.0, 1.0, f"d{h.tile}", j.espelhar, (1.6, 1.6, 1.6) if piscar else (1, 1, 1)))
                    sombras.append((p - (0.22, 0, 0.22), p + (0.22, 0.8, 0.22)))
            for npc in self.npcs:
                bb.append((npc.pos, 1.0, 1.0, f"d{npc.tile}", False, (1, 1, 1)))
                sombras.append((npc.pos - (0.22, 0, 0.22), npc.pos + (0.22, 0.8, 0.22)))
            for p, aberto in self.baus:
                bb.append((p, 0.8, 0.8, f"d{BAU_ABERTO if aberto else BAU_FECHADO}", False, (1, 1, 1)))
            for m in self.monstros_mapa:
                p = m.p + ((0, 0.6 + 0.2 * math.sin(self.t * 3 + m.inicio[0]), 0) if m.voa else (0, 0, 0))
                bb.append((p, 1.0, 1.0, f"d{m.tile}", m.espelhar, (1, 1, 1)))
                sombras.append((m.p - (0.22, 0, 0.22), m.p + (0.22, 0.8, 0.22)))
            if self.chefe_vivo:
                bb.append((self.chefe_pos, 2.0, 2.0, "d87", True, (1.1, 0.85, 0.85)))
                sombras.append((self.chefe_pos - (0.4, 0, 0.4), self.chefe_pos + (0.4, 1.7, 0.4)))
        r.definir_billboards(np.array([x[0] for x in bb], np.float32), [(x[1], x[2]) for x in bb],
                             [self.uv(x[3]) for x in bb], [x[4] for x in bb], [x[5] for x in bb])
        # tudo o que está de pé faz sombra pela caixa substituta, desenhada no stencil DEPOIS de os
        # billboards receberem a luz (assim nenhum fica dentro da própria sombra)
        r.caixas_sombra_dinamicas = (np.array([np.concatenate(s) for s in sombras], np.float32)
                                     if sombras else np.zeros((0, 6), np.float32))
        r.desenhar(self.cam)

        sup = self.janela.ui
        sup.fill((0, 0, 0, 0))
        self._desenhar_ui(sup)
        if self.fade > 0:
            sup.blit(self._velo(int(255 * min(1.0, self.fade))), (0, 0))
        self.janela.desenhar_ui()
        if apresentar:
            self.janela.apresentar()

    def _velo(self, alfa):
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        s.fill((255, 255, 255, alfa))
        return s

    def _desenhar_ui(self, sup):
        if self.estado == "titulo":
            janela(sup, (W // 2 - 360, 150, 720, 260), 200)
            texto(sup, "Cristais de Aurel", W // 2, 230, 64, (255, 235, 150), True, "center")
            texto(sup, "um pequeno RPG nas terras de Aurel", W // 2, 300, 24, (220, 230, 255), ancora="center")
            if int(self.t * 2) % 2 == 0:
                texto(sup, "Enter: começar", W // 2, 360, 26, (255, 255, 255), True, "center")
            texto(sup, "WASD anda · Q/E gira a câmera · Enter fala/abre · Esc menu",
                  W // 2, H - 60, 18, (230, 235, 255), ancora="center")
            texto(sup, "Engine2D (modo 3D) + AgentDSL · imagens e sons: Kenney (CC0)", W // 2, H - 32, 15,
                  (190, 200, 230), ancora="center")
            return
        if self.estado == "final":
            janela(sup, (W // 2 - 420, 120, 840, 330), 210)
            linhas = ["O Capitão Chifrudo foi derrotado!",
                      "O grande cristal voltou para a vila e a paz voltou a Aurel.",
                      f"Tomé, Lia e Iara terminaram a aventura no nível {self.herois[0].nivel}.",
                      "", "Obrigado por jogar!"]
            for i, s in enumerate(linhas):
                texto(sup, s, W // 2, 160 + i * 48, 30 if i == 0 else 24,
                      (255, 235, 150) if i in (0, 4) else (255, 255, 255), i in (0, 4), "midtop")
            if self.t > 2:
                texto(sup, "Enter: voltar ao título", W // 2, 410, 18, (200, 210, 240), ancora="center")
            return
        if self.estado == "batalha":
            self.batalha.desenhar_ui(sup, self.projetar)
            return
        # ---- exploração ----
        r = janela(sup, (16, 14, 300, 54), 200)
        texto(sup, f"Ouro: {self.ouro}", r.x + 18, r.y + 12, 22, (255, 225, 120), True)
        texto(sup, "Esc: menu", r.right - 14, r.y + 16, 16, (200, 210, 240), ancora="topright")
        for i, h in enumerate(self.herois):
            x = 16 + i * 200
            rr = janela(sup, (x, H - 86, 190, 72), 200)
            texto(sup, f"{h.nome}  Nv{h.nivel}", rr.x + 12, rr.y + 6, 18, (255, 255, 255), True)
            barra(sup, rr.x + 12, rr.y + 36, 166, 10, h.hp / h.hp_max, (90, 220, 110))
            barra(sup, rr.x + 12, rr.y + 52, 166, 7, h.mp / max(1, h.mp_max), (90, 140, 255))
        j = self.jogador
        dica = None
        for npc in self.npcs:
            if np.linalg.norm((npc.pos - j.p) * (1, 0.3, 1)) < 1.8:
                dica = f"Enter: falar com {npc.nome}"
        for p, aberto in self.baus:
            if not aberto and np.linalg.norm((p - j.p) * (1, 0.3, 1)) < 1.5:
                dica = "Enter: abrir o baú"
        if dica and self.dialogo is None:
            x, y = self.projetar(j.p + (0, 1.6, 0))
            if x is not None:
                texto(sup, dica, x, y - 10, 20, (255, 245, 170), True, "midbottom")
        if self.mensagem and self.mensagem[1] > 0 and self.dialogo is None:
            rr = janela(sup, (W // 2 - 360, 84, 720, 50), 200)
            texto(sup, self.mensagem[0], rr.centerx, rr.centery, 20, (255, 255, 255), ancora="center")
        x, y = self.projetar(self.chefe_pos + (0, 4.6, -1.0))
        if self.chefe_vivo and x is not None and 0 < x < W and 0 < y < H:
            texto(sup, "castelo do Capitão", x, y, 16, (255, 200, 160), True, "center")
        if self.dialogo is not None:
            d = self.dialogo
            rr = janela(sup, (60, H - 250, W - 120, 150))
            texto(sup, d["linhas"][min(d["i"], len(d["linhas"]) - 1)], rr.x + 24, rr.y + 20, 22)
            if "escolha" in d:
                rc = janela(sup, (W - 480, H - 250 - 44 * len(d["escolha"]) - 30, 420, 44 * len(d["escolha"]) + 24))
                for k, s in enumerate(d["escolha"]):
                    if k == d["cursor"]:
                        cursor(sup, rc.x + 18, rc.y + 30 + k * 44)
                    texto(sup, s, rc.x + 40, rc.y + 16 + k * 44, 22)
                texto(sup, f"Ouro: {self.ouro}", rr.right - 20, rr.bottom - 34, 18, (255, 225, 120), ancora="topright")
            else:
                texto(sup, "Enter: continuar", rr.right - 20, rr.bottom - 34, 18, (200, 210, 240), ancora="topright")
        if self.estado == "pausa":
            rr = janela(sup, (W // 2 - 380, 110, 760, 470))
            texto(sup, "Grupo", rr.x + 30, rr.y + 20, 28, (255, 235, 150), True)
            for i, h in enumerate(self.herois):
                y = rr.y + 70 + i * 90
                texto(sup, f"{h.nome} — {h.classe}  (nível {h.nivel})", rr.x + 30, y, 22, (255, 255, 255), True)
                texto(sup, f"Vida {h.hp}/{h.hp_max}   Magia {h.mp}/{h.mp_max}   Exp {h.xp}/{h.xp_proximo()}",
                      rr.x + 30, y + 30, 18)
                texto(sup, f"Ataque {h.atk}  Defesa {h.df}  Poder mágico {h.mag}  Agilidade {h.agi}",
                      rr.x + 30, y + 54, 16, (200, 210, 240))
            itens = "   ".join(f"{n}: {q}" for n, q in self.itens.items())
            texto(sup, f"Itens — {itens}", rr.x + 30, rr.y + 350, 18, (255, 225, 160))
            texto(sup, f"Ouro: {self.ouro}", rr.x + 30, rr.y + 380, 18, (255, 225, 120))
            texto(sup, "Esc/Enter: voltar ao jogo   ·   Q: sair para o título", rr.centerx, rr.bottom - 30, 18,
                  (200, 210, 240), ancora="center")

    # --- execução -----------------------------------------------------------------------------------
    def executar(self, quadros=None):
        relogio = pygame.time.Clock()
        anterior = time.perf_counter()
        q = 0
        while True:
            agora = time.perf_counter()
            dt = min(agora - anterior, 0.05)
            anterior = agora
            eventos = pygame.event.get()
            for ev in eventos:
                if ev.type == pygame.QUIT:
                    return
                if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE and self.estado == "titulo":
                    return
            self.atualizar(dt, eventos, pygame.key.get_pressed())
            self.desenhar()
            q += 1
            if quadros is not None and q >= quadros:
                return
            relogio.tick(120)


def principal(argv=None, max_quadros=None):
    ap = argparse.ArgumentParser(description="Cristais de Aurel")
    ap.add_argument("--janela", action="store_true", help="abre numa janela em vez de tela cheia")
    a, _ = ap.parse_known_args(argv)
    oculto = os.environ.get("ENGINE2D_OCULTO") == "1"
    jogo = Jogo(visivel=not oculto, tela_cheia=not a.janela and not oculto, som=not oculto)
    try:
        jogo.executar(max_quadros)
    finally:
        jogo.janela.encerrar()
    return 0


if __name__ == "__main__":
    sys.exit(principal())
