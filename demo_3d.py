"""Ilha Flutuante: demo jogável do modo 3D da engine.

Cenário de blocos em 3D com câmera girável e personagens em sprites 2D (billboards), sombras por
volumes de sombra no stencil e view frustum culling por AABB.

    python demo_3d.py

Objetivo: juntar as 12 poções espalhadas pela ilha (uma fica no alto da torre) sem perder os 3
corações para os monstros.

Controles
    WASD / setas   andar (em relação à câmera)        Espaço   pular
    Q / E          girar a câmera 90° (de quina em quina)
    botão direito  arrastar gira a câmera livremente    roda     zoom
    N              dia / noite (à noite as lâmpadas acendem e também projetam sombra)
    Z              sombras: auto → z-fail → z-pass → sem sombra (auto usa z-pass quando a câmera
                   está fora das sombras e z-fail quando entra numa)
    C              liga/desliga o frustum culling
    F              congela o frustum (afaste a câmera para ver o que foi recortado)
    F3             painel de desempenho          R  recomeçar          Esc  sair

Opções: --captura arquivo.png  --quadros N  (tira uma foto da tela no quadro N e sai)
"""
from __future__ import annotations

import argparse
import math
import random
import sys
import time
from pathlib import Path

import numpy as np
import pygame

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))

from engine2d.textura import Textura  # noqa: E402
from engine2d.tres_d.gerador import gerar_ilha  # noqa: E402
from engine2d.tres_d.janela3d import Janela3D  # noqa: E402
from engine2d.tres_d.personagem import ALTURA, GRAVIDADE, RAIO, Corpo, uv_tile  # noqa: E402,F401

TILEMAP = RAIZ / "assets/kenney_tiny_dungeon/Tilemap/tilemap_packed.png"
CAVALEIRO, MAGO, SLIME, CARANGUEJO, FANTASMA, MORCEGO, POCAO, CORACAO = 97, 84, 108, 110, 121, 120, 114, 115
PULO, VELOCIDADE = 9.2, 5.0


class Jogo:
    def __init__(self, visivel=True):
        self.janela = Janela3D(1280, 720, titulo="Ilha Flutuante — Engine2D modo 3D", visivel=visivel,
                               vsync=visivel)
        self.r = self.janela.renderizador
        self.cam = self.janela.camera
        self.r.textura_billboards = Textura.de_arquivo(TILEMAP, filtro_suave=False)
        self.mundo, self.info = gerar_ilha(64, semente=4)
        self.r.carregar_mundo(self.mundo)
        self.caixas_cenario = self.r.caixas_sombra
        self._montar_objetos()
        self.noite = False
        self.mostrar_painel = True
        self.yaw_alvo = 45.0
        self.reiniciar()

    # --- montagem -----------------------------------------------------------------------------------
    def _montar_objetos(self):
        """Caixotes e postes de luz (objetos instanciados que também fazem sombra)."""
        rng = random.Random(9)
        base, tam, cor = [], [], []
        for x, y, z in self.info["livres"][300:340]:
            s = rng.choice((0.6, 0.8, 1.0))
            base.append((x, y, z))
            tam.append((s, s, s))
            cor.append((1, 1, 1, 1))
        self.lampadas = []
        for x, y, z in self.info["lampadas"]:
            base.append((x, y - 1.6, z))
            tam.append((0.18, 1.45, 0.18))
            cor.append((0.35, 0.3, 0.28, 1))
            base.append((x, y - 0.15, z))
            tam.append((0.36, 0.36, 0.36))
            cor.append((2.6, 2.3, 1.2, 1))
            self.lampadas.append((x, y + 0.35, z))
        base, tam = np.array(base, np.float32), np.array(tam, np.float32)
        self.r.definir_objetos(base, tam, np.array(cor, np.float32))
        mn = base - tam * np.array([0.5, 0, 0.5], np.float32)
        caixas_obj = np.concatenate([mn, mn + tam], axis=1)
        # a lâmpada em si não faz sombra (a luz sai de dentro dela)
        caixas_obj = caixas_obj[np.array(cor)[:, 0] < 2]
        self.r.caixas_sombra = np.concatenate([self.caixas_cenario, caixas_obj]).astype(np.float32)

    def reiniciar(self):
        rng = random.Random(21)
        livres = self.info["livres"]
        tx, ty, tz = self.info["torre"]
        # começa no lugar mais aberto (nada alto em volta tapando a câmera), com o mago do lado
        def abertura(p):
            x, y, z = int(p[0]), p[1], int(p[2])
            return max(self.mundo.altura(a, b) for a in range(x - 4, x + 5, 2) for b in range(z - 4, z + 5, 2)) - y
        inicio = min(livres[:120], key=abertura)
        sx, sy, sz = inicio
        self.jogador = Corpo(self.mundo, sx, sy, sz, CAVALEIRO)
        mx, mz = sx + 1.5, sz + 1.0
        self.mago = Corpo(self.mundo, mx, self.mundo.altura(int(mx), int(mz)), mz, MAGO)
        self.mago.espelhar = True
        self.pocoes = [np.array(p, float) for p in livres[5:5 + 11 * 17:17]] + [np.array((tx, ty, tz))]
        self.monstros = []
        for i, p in enumerate(livres[200:200 + 7]):
            tile, voa = [(SLIME, False), (CARANGUEJO, False), (FANTASMA, True), (MORCEGO, True)][i % 4]
            c = Corpo(self.mundo, p[0], p[1] + (1.2 if voa else 0), p[2], tile, 0.9, voa)
            c.dir = rng.uniform(0, 2 * math.pi)
            c.troca = rng.uniform(1, 3)
            self.monstros.append(c)
        self.vidas = 3
        self.invencivel = 0.0
        self.pegas = 0
        self.tempo = 0.0
        self.mensagem = "Junte as 12 poções! (o mago sabe onde fica a última)"
        self.tempo_msg = 5.0
        self.venceu = False
        self.cam.alvo = self.jogador.p + (0, 1, 0)

    # --- lógica -------------------------------------------------------------------------------------
    def atualizar(self, dt, teclas, eventos):
        cam = self.cam
        for ev in eventos:
            if ev.type == pygame.KEYDOWN:
                k = ev.key
                if k == pygame.K_q:
                    self.yaw_alvo += 90
                elif k == pygame.K_e:
                    self.yaw_alvo -= 90
                elif k == pygame.K_n:
                    self.noite = not self.noite
                elif k == pygame.K_z:
                    modos = self.r.MODOS_SOMBRA
                    self.r.modo_sombra = modos[(modos.index(self.r.modo_sombra) + 1) % len(modos)]
                elif k == pygame.K_c:
                    self.r.culling = not self.r.culling
                elif k == pygame.K_f:
                    self.r.frustum_congelado = None if self.r.frustum_congelado is not None \
                        else cam.view_proj_culling()
                elif k == pygame.K_F3:
                    self.mostrar_painel = not self.mostrar_painel
                elif k == pygame.K_r:
                    self.reiniciar()
            elif ev.type == pygame.MOUSEWHEEL:
                cam.distancia = float(np.clip(cam.distancia * (0.9 ** ev.y), 5, 90))
            elif ev.type == pygame.MOUSEMOTION and ev.buttons[2]:
                self.yaw_alvo -= ev.rel[0] * 0.3
                cam.yaw -= ev.rel[0] * 0.3
                cam.pitch = float(np.clip(cam.pitch + ev.rel[1] * 0.25, 8, 85))
        # giro suave até o ângulo alvo (as voltas de 90° do Q/E)
        cam.yaw += (self.yaw_alvo - cam.yaw) * min(1.0, dt * 8)

        if self.venceu:
            self.tempo_msg = 1.0
        self.tempo += dt
        j = self.jogador
        frente, direita = cam.frente_plana(), cam.direita()
        ix = (teclas[pygame.K_d] or teclas[pygame.K_RIGHT]) - (teclas[pygame.K_a] or teclas[pygame.K_LEFT])
        iz = (teclas[pygame.K_w] or teclas[pygame.K_UP]) - (teclas[pygame.K_s] or teclas[pygame.K_DOWN])
        mov = direita * ix + frente * iz
        n = np.linalg.norm(mov)
        if n > 0:
            mov = mov / n * VELOCIDADE * dt
            if ix:
                j.espelhar = ix < 0
        if teclas[pygame.K_SPACE] and j.no_chao:
            j.vy = PULO
            j.no_chao = False
        j.mover(mov[0], mov[2], dt)
        if j.p[1] < -15:                          # caiu da ilha
            j.p = j.inicio.copy()
            j.vy = 0
            self._dano("Você caiu da ilha!")

        for m in self.monstros:
            m.troca -= dt
            if m.troca < 0:
                m.dir, m.troca = random.uniform(0, 2 * math.pi), random.uniform(1.5, 3.5)
            v = 1.6 if not m.voa else 2.2
            dx, dz = math.cos(m.dir) * v * dt, math.sin(m.dir) * v * dt
            ax, az = int(m.p[0] + dx * 8), int(m.p[2] + dz * 8)
            if self.mundo.altura(ax, az) == 0:      # não anda para fora da ilha
                m.dir += math.pi
                continue
            if not m.mover(dx, dz, dt, subir_degrau=not m.voa):
                m.dir += math.pi / 2
            m.espelhar = math.cos(m.dir) * direita[0] + math.sin(m.dir) * direita[2] < 0
            if m.voa:
                chao = self.mundo.altura(int(m.p[0]), int(m.p[2]))
                m.p[1] += ((chao + 1.4 + 0.3 * math.sin(self.tempo * 3 + m.inicio[0])) - m.p[1]) * min(1, dt * 3)
            if np.linalg.norm(m.p - j.p) < 0.75 and self.invencivel <= 0:
                empurrao = j.p - m.p
                empurrao[1] = 0
                empurrao /= max(1e-6, np.linalg.norm(empurrao))
                j.mover(empurrao[0] * 0.9, empurrao[2] * 0.9, 0)
                j.vy = 5
                self._dano("Ai! Um monstro te pegou.")
        self.invencivel -= dt

        for i in reversed(range(len(self.pocoes))):
            if np.linalg.norm(self.pocoes[i] + (0, 0.3, 0) - (j.p + (0, 0.4, 0))) < 0.8:
                del self.pocoes[i]
                self.pegas += 1
                if not self.pocoes:
                    self.venceu = True
                    self.mensagem = f"Você juntou as 12 poções em {self.tempo:.0f} s!  (R recomeça)"
                    self.tempo_msg = 1e9
                else:
                    self.mensagem, self.tempo_msg = f"Poção! ({self.pegas}/12)", 1.5
        if np.linalg.norm(self.mago.p - j.p) < 2.0 and not self.venceu:
            self.mensagem, self.tempo_msg = "Mago: a última poção está no alto da torre de pedra.", 0.5
        self.tempo_msg -= dt

        cam.alvo += (j.p + (0, 1.0, 0) - cam.alvo) * min(1.0, dt * 6)

    def _dano(self, texto):
        if self.invencivel > 0:
            return
        self.vidas -= 1
        self.invencivel = 1.5
        self.mensagem, self.tempo_msg = texto, 2.0
        if self.vidas <= 0:
            self.mensagem, self.tempo_msg = "Fim de jogo! Recomeçando...", 3.0
            vidas_msg = self.mensagem
            self.reiniciar()
            self.mensagem = vidas_msg

    # --- desenho ------------------------------------------------------------------------------------
    def desenhar(self, apresentar=True):
        r, j = self.r, self.jogador
        if self.noite:
            r.sol = None
            r.ambiente = (0.12, 0.13, 0.24)
            r.cor_ceu = (0.04, 0.05, 0.12)
            r.luzes = [{"pos": p, "cor": (1.0, 0.75, 0.4), "raio": 9.0, "sombras": True} for p in self.lampadas]
            r.luzes.append({"pos": tuple(j.p + (0, 1.6, 0)), "cor": (0.5, 0.6, 1.0), "raio": 5.0, "sombras": False})
        else:
            r.sol = {"direcao": (0.55, 0.75, 0.3), "cor": (1.0, 0.95, 0.82), "sombras": True}
            r.ambiente = (0.36, 0.40, 0.52)
            r.cor_ceu = (0.55, 0.75, 0.95)
            r.luzes = []
        bob = 0.15 * math.sin(self.tempo * 3)
        corpos = [self.mago] + self.monstros
        piscar = self.invencivel > 0 and int(self.invencivel * 10) % 2 == 0
        if not piscar:
            corpos = [j] + corpos
        pos = [c.p for c in corpos] + [p + (0, 0.25 + bob, 0) for p in self.pocoes]
        tam = [(c.tamanho, c.tamanho) for c in corpos] + [(0.7, 0.7)] * len(self.pocoes)
        uv = [uv_tile(c.tile) for c in corpos] + [uv_tile(POCAO)] * len(self.pocoes)
        esp = [c.espelhar for c in corpos] + [False] * len(self.pocoes)
        r.definir_billboards(np.array(pos, np.float32), tam, uv, esp)
        # caixas substitutas dos personagens: fazem a sombra deles no chão
        cs = np.array([c.p for c in [j] + corpos[1 if not piscar else 0:]], np.float32)
        r.caixas_sombra_dinamicas = np.concatenate([cs - (0.22, 0, 0.22), cs + (0.22, 0.8, 0.22)], axis=1)
        r.desenhar(self.cam)

        jl = self.janela
        coracoes = "♥ " * self.vidas + "· " * (3 - self.vidas)
        jl.texto(0, f"Poções {self.pegas}/12    Vidas {coracoes}   tempo {self.tempo:5.0f} s", 12, 10, 22)
        if self.tempo_msg > 0:
            jl.texto(1, self.mensagem, 12, 46, 20)
        if self.mostrar_painel:
            st = r.stats
            painel = (f"FPS {self.fps:5.1f}   quadro {self.ms_quadro:5.1f} ms\n"
                      f"culling {'LIGADO' if r.culling else 'desligado'}"
                      f"{'  (frustum congelado)' if r.frustum_congelado is not None else ''}\n"
                      f"pedaços {st.pedacos_desenhados}/{st.pedacos_total}   objetos {st.objetos_desenhados}/{st.objetos_total}"
                      f"   billboards {st.billboards_desenhados}/{st.billboards_total}\n"
                      f"triângulos {st.triangulos}   chamadas {st.chamadas}   luzes {st.luzes}\n"
                      f"sombras {r.modo_sombra}{' (z-fail agora)' if r.modo_sombra == 'auto' and st.luzes_zfail else ''}"
                      f": {st.volumes} caixas, {st.triangulos_sombra} triângulos\n"
                      f"CPU culling {st.ms_culling:4.2f} ms   volumes {st.ms_sombra_cpu:4.2f} ms\n"
                      f"WASD anda  Espaço pula  Q/E gira  N noite  Z sombra  C culling  F congela  F3 painel")
            jl.texto(2, painel, 12, jl.altura - 170, 16)
        if apresentar:
            jl.apresentar()

    def executar(self, quadros=None, captura=None):
        relogio = pygame.time.Clock()
        self.fps, self.ms_quadro = 0.0, 0.0
        anterior = time.perf_counter()
        q = 0
        rodando = True
        while rodando:
            agora = time.perf_counter()
            dt = min(agora - anterior, 0.05)
            anterior = agora
            eventos = pygame.event.get()
            for ev in eventos:
                if ev.type == pygame.QUIT or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE):
                    rodando = False
            t0 = time.perf_counter()
            self.atualizar(dt, pygame.key.get_pressed(), eventos)
            self.desenhar()
            self.ms_quadro += ((time.perf_counter() - t0) * 1000 - self.ms_quadro) * 0.1
            self.fps += (1 / max(dt, 1e-4) - self.fps) * 0.1
            q += 1
            if quadros is not None and q >= quadros:
                if captura:
                    self.janela.capturar(captura)
                rodando = False
            if not captura:
                relogio.tick(144)
        self.janela.encerrar()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--captura")
    ap.add_argument("--quadros", type=int)
    ap.add_argument("--noite", action="store_true")
    a = ap.parse_args()
    jogo = Jogo(visivel=not a.captura)
    jogo.noite = a.noite
    jogo.executar(a.quadros or (30 if a.captura else None), a.captura)


if __name__ == "__main__":
    main()
