"""Cristais de Aurel (ProjetoRPG): IA dos monstros na AgentDSL, mapa pintado e uma partida inteira."""
import random
import sys
from collections import deque
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parent.parent
SCRIPTS = RAIZ / "ProjetoRPG" / "Assets" / "Scripts"
sys.path.insert(0, str(SCRIPTS))


def test_monstros_compilam_sem_avisos_e_tem_os_numeros():
    import rpg
    from agentdsl.interpretador import compilar
    dsl = compilar(rpg.AGENTES.read_text(encoding="utf-8"), ambiente=rpg.AmbienteBatalha(), acoes=rpg.ACOES_DSL,
                   percepcoes=rpg.PERCEPCOES_DSL, alvos=rpg.ALVOS_DSL)
    assert dsl.avisos == []
    for grupo in rpg.GRUPOS:
        for modelo in grupo:
            m = rpg.Monstro(dsl, modelo)
            assert m.hp_max > 0 and m.atk > 0 and m.xp > 0 and m.nome


def test_capitao_fica_furioso_e_chama_reforcos():
    """Abaixo de 50% de vida o plano da fase 2 vale: fortalecer + chamar(diabrete, 2), uma vez só."""
    import rpg
    from agentdsl.interpretador import compilar
    amb = rpg.AmbienteBatalha()
    dsl = compilar(rpg.AGENTES.read_text(encoding="utf-8"), ambiente=amb, acoes=rpg.ACOES_DSL,
                   percepcoes=rpg.PERCEPCOES_DSL, alvos=rpg.ALVOS_DSL)
    ag = rpg.Monstro(dsl, "capitao").ag
    dsl.executar_ate_estabilizar()

    def turno(vida, rodada):
        for nome, v in (("vida", vida), ("rodada", rodada), ("aliados", 1)):
            for _, antigo in ag.crencas_com(nome, 1):
                ag.remover(nome, antigo)
            ag.adicionar(nome, (v,))
        amb.acoes.clear()
        ag.adicionar("meu_turno")
        dsl.executar_ate_estabilizar()
        ag.remover("meu_turno")
        dsl.executar_ate_estabilizar()
        return [(n, a) for _, n, a in amb.acoes]

    assert ("chamar", ["diabrete", 2]) in turno(45, 1)
    assert not any(n == "chamar" for n, _ in turno(40, 2))


def test_mapa_tem_caminho_da_vila_ao_castelo():
    from mapa import Mapa
    m = Mapa(semente=7)
    ini = (15, 38)
    alvo = (int(m.portao[0]), int(m.portao[1] + 0.6))
    assert not m.solido[ini[1], ini[0]]
    vistos, fila = {ini}, deque([ini])
    while fila:
        x, z = fila.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (x + dx, z + dz)
            if 0 <= n[0] < m.W and 0 <= n[1] < m.D and n not in vistos and not m.solido[n[1], n[0]]:
                vistos.add(n)
                fila.append(n)
    assert alvo in vistos
    for nome, (x, z) in m.portas.items():
        assert (int(x), int(z)) in vistos, nome


@pytest.mark.gpu
def test_rodar_abre_o_projeto_3d():
    import rodar
    assert rodar.main([str(RAIZ / "ProjetoRPG")], max_quadros=20) == 0


@pytest.mark.gpu
def test_partida_inteira_ate_o_final():
    import pygame
    import rpg
    random.seed(4)
    jogo = rpg.Jogo(visivel=False, tela_cheia=False, som=False)

    class SemTeclas:
        def __getitem__(self, k):
            return False

    def tecla(k):
        return [pygame.event.Event(pygame.KEYDOWN, key=k)]

    def lutar(limite=40000):
        n = 0
        while jogo.estado == "batalha" and n < limite:
            b = jogo.batalha
            ev = []
            if b.estado == "menu":
                ev = tecla(random.choice([pygame.K_RETURN, pygame.K_RETURN, pygame.K_DOWN, pygame.K_ESCAPE]))
            elif b.estado in ("vitoria", "derrota", "fugiu"):
                ev = tecla(pygame.K_RETURN)
            jogo.atualizar(1 / 30, ev, SemTeclas())
            n += 1
        return n

    jogo.atualizar(1 / 30, tecla(pygame.K_RETURN), SemTeclas())
    assert jogo.estado == "explorar"
    # loja: compra uma poção
    jogo.jogador.p = jogo.npcs[2].pos + (0.6, 0, 0)
    jogo.atualizar(1 / 30, tecla(pygame.K_RETURN), SemTeclas())
    jogo.atualizar(1 / 30, tecla(pygame.K_RETURN), SemTeclas())
    assert jogo.itens["Poção"] == 4 and jogo.ouro == 35
    jogo.atualizar(1 / 30, tecla(pygame.K_ESCAPE), SemTeclas())
    # uma batalha comum
    jogo._comecar_batalha(jogo.monstros_mapa[0])
    lutar()
    assert jogo.estado == "explorar"
    # grupo forte contra o chefe
    for h in jogo.herois:
        for _ in range(9):
            h.ganhar_xp(h.xp_proximo())
        h.hp, h.mp = h.hp_max, h.mp_max
    jogo.imune = 0
    jogo.jogador.p = jogo.chefe_pos.copy()
    jogo.atualizar(1 / 30, [], SemTeclas())
    assert jogo.dialogo is not None
    for _ in range(2):
        jogo.atualizar(1 / 30, tecla(pygame.K_RETURN), SemTeclas())
    assert jogo.estado == "batalha" and jogo.batalha.chefe
    lutar()
    assert jogo.estado == "final" and not jogo.chefe_vivo
    jogo.desenhar(apresentar=False)
    img = jogo.janela.ler_pixels()
    assert img.std() > 10                       # desenhou alguma coisa (não é tela lisa)
    jogo.janela.encerrar()
