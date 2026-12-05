"""Testes funcionais da engine (sem GPU): transformações, camadas, seleção, GameObjects e física."""
import math
from pathlib import Path

import numpy as np
import pytest

from conftest import TexturaFalsa
from engine2d import (Camera2D, Cena, Colisor, Componente, CorpoRigido, GameObject, ListaRenderizacao,
                      Sprite, Transformacao)
from engine2d import matematica as M


def test_modelo_igual_a_produto_T_R_S():
    for (tx, ty, th, sx, sy) in [(0, 0, 0, 1, 1), (10, -5, 30, 2, 0.5), (-3, 7, 270, 1.5, 3)]:
        esperado = M.translacao(tx, ty) @ M.rotacao(th) @ M.escala(sx, sy)
        assert np.allclose(M.modelo(tx, ty, th, sx, sy), esperado, atol=1e-5)


def test_ordem_das_transformacoes_importa():
    # T·R·S ≠ S·R·T: escala aplicada primeiro, translação por último.
    a = M.translacao(10, 0) @ M.rotacao(90) @ M.escala(2, 1)
    b = M.escala(2, 1) @ M.rotacao(90) @ M.translacao(10, 0)
    assert not np.allclose(a, b)
    # vértice (1, 0): escala → (2, 0); rotação 90° → (0, 2); translação → (10, 2)
    assert np.allclose(M.aplicar(a, 1, 0), (10, 2), atol=1e-5)


def test_modelo_vetorizado_confere_com_escalar():
    rng = np.random.default_rng(0)
    vals = [rng.uniform(-100, 100, 50) for _ in range(5)]
    vet = M.modelo_vetorizado(*vals)
    for i in range(50):
        assert np.allclose(vet[i], M.modelo(*(v[i] for v in vals)), atol=1e-4)


def test_ortografica_leva_cantos_para_ndc():
    p = M.ortografica(0, 800, 0, 600)
    assert np.allclose(M.aplicar(p, 0, 0), (-1, -1))
    assert np.allclose(M.aplicar(p, 800, 600), (1, 1))
    assert np.allclose(M.aplicar(p, 400, 300), (0, 0))


def test_transformacao_cache_e_operacoes():
    t = Transformacao(5, 5)
    m1 = t.matriz()
    assert t.matriz() is m1            # não recalcula sem mudança
    t.transladar(5, -5)
    t.rotacionar(370)
    t.escalar(2)
    assert (t.x, t.y) == (10, 0)
    assert math.isclose(t.rotacao, 10)
    assert (t.sx, t.sy) == (2, 2)
    assert t.matriz() is not m1


def test_camadas_menores_desenhadas_primeiro_e_ordem_estavel():
    cena = ListaRenderizacao()
    tex = TexturaFalsa()
    a = cena.adicionar(Sprite(tex, camada=2, nome="a"))
    b = cena.adicionar(Sprite(tex, camada=0, nome="b"))
    c = cena.adicionar(Sprite(tex, camada=2, nome="c"))
    d = cena.adicionar(Sprite(tex, camada=1, nome="d"))
    assert [s.nome for s in cena.ordenados()] == ["b", "d", "a", "c"]
    n = cena.ordenacoes
    cena.ordenados()
    assert cena.ordenacoes == n        # sem mudanças, não reordena
    b.camada = 5                       # mudar a camada invalida a ordem
    assert [s.nome for s in cena.ordenados()] == ["d", "a", "c", "b"]
    cena.remover(a)
    assert [s.nome for s in cena.ordenados()] == ["d", "c", "b"]


def test_agrupar_texturas_mantem_ordem_entre_camadas():
    cena = ListaRenderizacao(agrupar_texturas=True)
    t1, t2 = TexturaFalsa(id_=1), TexturaFalsa(id_=2)
    for i, (tex, cam) in enumerate([(t2, 1), (t1, 1), (t2, 0), (t1, 0)]):
        cena.adicionar(Sprite(tex, camada=cam, nome=str(i)))
    ordem = cena.ordenados()
    assert [s.camada for s in ordem] == [0, 0, 1, 1]
    assert [s.textura.id for s in ordem] == [1, 2, 1, 2]


def test_selecao_respeita_rotacao_e_camada():
    cena = ListaRenderizacao()
    tex = TexturaFalsa(100, 20)
    fundo = cena.adicionar(Sprite(tex, x=0, y=0, camada=0, nome="fundo"))
    frente = cena.adicionar(Sprite(tex, x=0, y=0, camada=3, rotacao=90, nome="frente"))
    # Girado 90°, "frente" ocupa 20 de largura x 100 de altura.
    assert frente.contem_ponto(0, 40) and not frente.contem_ponto(40, 0)
    assert cena.sprite_em(0, 40) is frente
    assert cena.sprite_em(40, 0) is fundo
    assert cena.sprite_em(500, 500) is None


def test_camera_tela_para_mundo():
    cam = Camera2D(800, 600)
    cam.x, cam.y, cam.zoom = 100, 50, 2
    # O centro da tela mostra (cam.x, cam.y)
    assert np.allclose(cam.tela_para_mundo(400, 300), (100, 50))
    # 100 px à direita na tela = 50 unidades no mundo com zoom 2
    assert np.allclose(cam.tela_para_mundo(500, 300), (150, 50))


# ---------------------------------------------------------------- GameObject / Transform
def test_hierarquia_compoe_poses():
    pai = GameObject("pai", x=100, y=50, rotacao=90, escala=2)
    filho = GameObject("filho", x=10, y=0, pai=pai)
    x, y, r, sx, sy = filho.transform.mundo()
    # (10, 0) escalado por 2 → (20, 0); girado 90° → (0, 20); somado ao pai → (100, 70)
    assert np.allclose((x, y, r, sx), (100, 70, 90, 2), atol=1e-6)
    filho.transform.posicao_mundo = (0, 0)          # definir no mundo ajusta o local
    assert np.allclose(filho.transform.posicao_mundo, (0, 0), atol=1e-6)
    with pytest.raises(ValueError):
        pai.transform.definir_pai(filho.transform)    # ciclo


def test_ciclo_de_vida_dos_componentes():
    eventos = []

    class Registro(Componente):
        def iniciar(self):
            eventos.append("iniciar")

        def atualizar(self, dt):
            eventos.append("atualizar")

        def atualizar_tardio(self, dt):
            eventos.append("tardio")

        def ao_destruir(self):
            eventos.append("destruir")

    cena = Cena()
    go = cena.criar("x", componentes=[Registro()])
    cena.atualizar(0.1)
    cena.atualizar(0.1)
    go.destruir()
    assert go in cena.objetos            # Destroy acontece no fim do quadro
    cena.atualizar(0.1)
    assert eventos == ["iniciar", "atualizar", "tardio", "atualizar", "tardio", "atualizar", "tardio", "destruir"]
    assert go not in cena.objetos and go.destruido


def test_destruir_pai_destroi_filhos_e_encontrar():
    cena = Cena()
    pai = cena.criar("pai")
    filho = cena.criar("filho", pai=pai)
    assert cena.encontrar("filho") is filho
    pai.destruir()
    cena.atualizar(0)
    assert filho.destruido and cena.encontrar("filho") is None


def test_fisica_separa_corpos_e_dispara_eventos():
    entradas = []

    class Ouvinte(Componente):
        def ao_entrar_colisao(self, outro):
            entradas.append(outro.gameobject.nome)

    cena = Cena()
    a = cena.criar("a", 0, 0, componentes=[CorpoRigido(), Colisor(raio=10), Ouvinte()])
    cena.criar("parede", 12, 0, componentes=[Colisor(forma="caixa", largura=10, altura=40)])
    cena.criar("sensor", -5, 0, componentes=[Colisor(raio=4, gatilho=True)])
    cena.atualizar(1 / 60)
    assert sorted(entradas) == ["parede", "sensor"]
    # círculo (raio 10) invade 3 px a parede (borda em x=7); a parede é estática,
    # então só o corpo dinâmico é empurrado: o centro vai para x = -3. O gatilho não empurra.
    assert abs(a.transform.x - (-3)) < 1e-6
    entradas.clear()
    cena.atualizar(1 / 60)
    assert entradas == []                 # "entrar" só no primeiro contato


def test_camadas_de_colisao_e_consultas():
    cena = Cena()
    cena.fisica.ignorar("tiro", "tiro")
    for k in range(3):
        cena.criar(f"t{k}", 0, 0, componentes=[Colisor(raio=5, camada_fisica="tiro", gatilho=True)])
    cena.criar("alvo", 100, 0, componentes=[Colisor(raio=5, camada_fisica="inimigo")])
    cena.atualizar(0)
    assert cena.fisica.contatos_quadro == 0
    assert [c.gameobject.nome for c in cena.fisica.consultar_circulo(95, 0, 2, "inimigo")] == ["alvo"]
    assert cena.fisica.mais_proximo(0, 0, "inimigo").gameobject.nome == "alvo"


def test_cena_json_e_prefab():
    cena = Cena()
    pai = cena.criar("pai", 5, 6, componentes=[CorpoRigido(vx=3)])
    cena.criar("filho", 1, 2, pai=pai, componentes=[Colisor(raio=7, gatilho=True)])
    dados = cena.para_dict()
    nova = Cena()
    nova.carregar_dict(dados)
    p2 = nova.encontrar("pai")
    assert p2.obter(CorpoRigido).vx == 3 and p2.transform.x == 5
    f2 = nova.encontrar("filho")
    assert f2.pai is p2 and f2.obter(Colisor).raio == 7 and f2.obter(Colisor).gatilho
    nova.registrar_prefab("bala", {"nome": "bala", "componentes": [{"tipo": "CorpoRigido", "campos": {"vx": 1}}]})
    b = nova.instanciar("bala", 10, 20, CorpoRigido__vx=9)
    assert (b.transform.x, b.transform.y, b.obter(CorpoRigido).vx) == (10, 20, 9)


def test_campos_invalidos_sao_recusados():
    with pytest.raises(TypeError):
        Colisor(raiio=3)


@pytest.mark.gpu
def test_demo_roda_alguns_quadros():
    pytest.importorskip("OpenGL")
    import demo_engine
    demo_engine.main(max_quadros=5)


@pytest.mark.gpu
@pytest.mark.parametrize("projeto", ["ProjetoArena", "ProjetoTorres", "ProjetoSorveteria", "ProjetoSorveteriaV1", "ProjetoNavinha",
                                     "ProjetoPlataforma"])
def test_jogos_rodam_alguns_quadros(projeto):
    pytest.importorskip("OpenGL")
    import os
    import rodar
    cwd = os.getcwd()
    try:
        assert rodar.main([str(Path(__file__).resolve().parent.parent / projeto)], max_quadros=30) == 0
    finally:
        os.chdir(cwd)


def _motor_oculto(pasta=None, tamanho=(320, 240)):
    from engine2d import Motor
    return Motor(*tamanho, visivel=False, editor=False, vsync=False, pasta_assets=pasta)


@pytest.mark.gpu
def test_particulas_nascem_andam_e_somem():
    pytest.importorskip("OpenGL")
    from engine2d import EmissorParticulas
    m = _motor_oculto(Path(__file__).resolve().parent.parent)
    try:
        cena = Cena()
        m.carregar_cena(cena)
        go = cena.criar("boom", 100, 100, componentes=[
            EmissorParticulas(imagem="assets/estrela.png", rajada=20, taxa=0, emitindo=False, vida=0.3,
                              vida_variacao=0, destruir_ao_fim=True, area_largura=40)])
        m.passo(1 / 60)
        em = go.obter(EmissorParticulas)
        assert em.quantidade == 20 and len(cena.lista) == 1     # as 20 entram como UM bloco de instâncias
        xs = {round(x) for x in em.posicoes[:, 0]}
        assert len(xs) > 5                       # nasceram espalhadas na área de 40 px
        for _ in range(30):
            m.passo(1 / 60)
        assert em.quantidade == 0 and go.destruido and len(cena.lista) == 0
        # emissor desligado: as partículas somem em vez de congelar na tela
        go2 = cena.criar("fogo", 0, 0, componentes=[EmissorParticulas(imagem="assets/estrela.png", taxa=60)])
        for _ in range(10):
            m.passo(1 / 60)
        assert go2.obter(EmissorParticulas).quantidade > 0
        go2.ativo = False
        m.passo(1 / 60)
        assert go2.obter(EmissorParticulas).quantidade == 0 and not cena.lista.ordenados()[0].visivel
    finally:
        m.encerrar()


@pytest.mark.gpu
def test_fundo_rolante_cobre_a_area_e_rola():
    pytest.importorskip("OpenGL")
    from engine2d import FundoRolante
    m = _motor_oculto(Path(__file__).resolve().parent.parent)
    try:
        cena = Cena()
        m.carregar_cena(cena)
        go = cena.criar("fundo", 160, 120, componentes=[
            FundoRolante(imagem="assets/estrela.png", velocidade_y=-100, largura=320, altura=240)])
        m.passo(1 / 60)
        f = go.obter(FundoRolante)
        cols, linhas, tw, th = f._grade
        assert cols * tw >= 320 + tw and linhas * th >= 240 + th
        y0 = min(sp.y for sp in f._sprites)
        m.passo(0.1)
        assert min(sp.y for sp in f._sprites) != y0                # rolou
        xs = [sp.x - sp.largura / 2 for sp in f._sprites]
        assert min(xs) <= 0 and max(sp.x + sp.largura / 2 for sp in f._sprites) >= 320   # cobre a tela
    finally:
        m.encerrar()


@pytest.mark.gpu
def test_trocar_cena_pelo_arquivo_e_reiniciar(tmp_path):
    pytest.importorskip("OpenGL")
    a = tmp_path / "a.cena"
    b = tmp_path / "b.cena"
    for arq in (a, b):
        c = Cena(arq.stem)
        c.criar(f"obj_{arq.stem}")
        c.salvar(arq)
    m = _motor_oculto()
    try:
        cena = Cena()
        cena.carregar(a)
        m.carregar_cena(cena)
        m.trocar_cena(str(b))
        m.passo(1 / 60)
        assert m.cena.nome == "b" and m.cena.encontrar("obj_b") is not None
        m.cena.criar("extra")
        m.reiniciar_cena()
        m.passo(1 / 60)
        assert m.cena.nome == "b" and m.cena.encontrar("extra") is None
        assert m.audio.ok is False          # janela oculta = sem som (e sem erro ao tocar)
        m.audio.tocar("nao_existe.ogg")
    finally:
        m.encerrar()


@pytest.mark.gpu
def test_navinha_setor_1_ate_o_setor_2(tmp_path):
    """Joga a navinha com teclas simuladas: menu → fase → 7 ondas da DSL → chefe do setor 1 → começa o
    setor 2 (fundo e nome mudam, a barra do chefe some). A campanha inteira (3 setores) leva ~7 min."""
    pytest.importorskip("OpenGL")
    import os
    import shutil
    import pygame
    import agentdsl.componente  # noqa: F401
    from engine2d.projeto import Projeto
    raiz = tmp_path / "Navinha"         # numa cópia: o recorde de quem joga não é mexido
    shutil.copytree(Path(__file__).resolve().parent.parent / "ProjetoNavinha", raiz,
                    ignore=shutil.ignore_patterns("Library", "Saves", "__pycache__"))
    cwd = os.getcwd()
    proj = Projeto(raiz)
    try:
        os.chdir(raiz)
        proj.carregar_scripts()
        assert not proj.erros_scripts, proj.erros_scripts
        m = _motor_oculto(raiz, (proj.largura, proj.altura))
        cena = Cena("Menu")
        cena.carregar(proj.cena_inicial)
        m.carregar_cena(cena)

        def tecla(nome, baixo=True):
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN if baixo else pygame.KEYUP,
                                                 key=pygame.key.key_code(nome), mod=0, unicode="", scancode=0))

        def quadro():
            m.entrada.novo_quadro()
            for ev in pygame.event.get():
                m.entrada.processar(ev)
            m.passo(1 / 60)
            m.quadro += 1

        for _ in range(10):
            quadro()
        tecla("space")
        for _ in range(3):              # a troca de cena acontece no começo do quadro seguinte
            quadro()
        tecla("space", False)
        quadro()
        tecla("space")                  # segura o tiro na fase
        assert m.cena.nome == "Fase1"
        import Navinha as N
        lado = "right"
        tecla(lado)
        ondas = set()
        for _ in range(200 * 60):
            quadro()
            j = N.jogador(m.cena)
            if j.transform.x > 960 and lado == "right":
                tecla("right", False); lado = "left"; tecla("left")       # noqa: E702
            elif j.transform.x < 320 and lado == "left":
                tecla("left", False); lado = "right"; tecla("right")      # noqa: E702
            j.vidas = max(j.vidas, 2)
            diretor = m.cena.servicos["agentes"].sis.agentes["diretor"]
            ondas |= {a[0] for _, a in diretor.crencas_com("onda", 1)}
            if 8 in ondas:
                break
        h = N.hud(m.cena)
        assert set(range(1, 9)) <= ondas, (sorted(ondas), h.pontos)
        assert h.setor[0] == 2 and h.vida_chefe is None and h.pontos > 5000
        fundo = m.cena.encontrar("Fundo").obter("FundoRolante")
        assert fundo.imagem.endswith("blue.png")
        assert m.erro_atual is None
        m.encerrar()
    finally:
        proj.descarregar()
        os.chdir(cwd)


@pytest.mark.gpu
def test_sorveteria_fases_com_as_solucoes(tmp_path):
    """A Fábrica de Sorvete nova: cada fase vence com a solução dela (é o que o demo digita),
    os erros caem na janela e linha certas e a memória da fase 6 é necessária de verdade."""
    pytest.importorskip("OpenGL")
    import os
    import random
    import shutil
    import agentdsl.componente  # noqa: F401
    from engine2d import Cena, Motor
    from engine2d.projeto import Projeto
    random.seed(1)
    origem = Path(__file__).resolve().parent.parent / "ProjetoSorveteria"
    raiz = tmp_path / "Sorveteria"
    shutil.copytree(origem, raiz, ignore=shutil.ignore_patterns("Library", "Saves", "__pycache__"))
    cwd = os.getcwd()
    proj = Projeto(raiz)
    try:
        os.chdir(raiz)
        proj.carregar_scripts()
        assert not proj.erros_scripts, proj.erros_scripts
        motor = Motor(1280, 720, "t", pasta_assets=raiz, editor=False, visivel=False, vsync=False)
        cena = Cena("Loja")
        cena.carregar(proj.cena_inicial)
        motor.carregar_cena(cena)
        motor.passo(1 / 60)
        ui, loja = cena.servicos["interface"], cena.servicos["loja"]
        assert ui.tela == "inicio"

        def rodar_ate_acabar(limite=600):
            while loja.estado == "jogando" and loja.tempo < limite:
                motor.entrada.novo_quadro()
                motor.escala_tempo = 4.0
                motor.passo(1 / 60)
                motor.quadro += 1

        # erro de sintaxe: aparece na janela e na linha certas, e nada começa a rodar
        ui.abrir_fase(7)
        assert ui.abas == ["robo1", "robo2"] and loja.estado == "pronta"
        ui.editores["robo1"].definir_texto(ui.loja.fase["solucao"]["robo1"])
        ui.editores["robo2"].definir_texto("+pronto <- pegar_da_bancada\n    entregar.")
        assert not ui.executar()
        assert ui.aba == "robo2" and ui.erros["robo2"][0][0] == 2 and not ui.erros["robo1"]
        assert loja.estado == "pronta"
        # autocompletar: "peg" sugere os comandos de pegar
        ed = ui.editores["robo1"]
        assert any(s[1] == "pegar_casquinha" for s in ui._sugestoes("peg", ed))

        for i in (0, 2, 4, 6, 7, 8, 9, 10, 11, 12):
            ui.abrir_fase(i)
            ui.mostrar_solucao()
            assert ui.executar(), (i, ui.erros)
            rodar_ate_acabar()
            assert loja.estado == "vitoria", (i, loja.estado, loja.tempo, list(loja.log)[-5:])
            assert loja.estrelas >= 1
            if i in (7, 8, 9, 10, 12):
                assert motor.paineis["f2"].srv.sis.stats["mensagens"] > 0, i
        assert len(loja.robos()) >= 4 and loja.progresso.get("zerou")

        # fase 6 (Memória) com a solução da fase 5, sem memória: a máquina entope e as vendas voltam a zero
        from Fases import FASES
        ui.abrir_fase(5)
        for alvo, ed in ui.editores.items():
            ed.definir_texto(FASES[4]["solucao"][alvo])
        assert ui.executar()
        rodar_ate_acabar(limite=90)
        assert loja.estado == "jogando" and loja.vendas < 8
        assert any("entupiu" in l for l, _ in loja.log)
        assert (raiz / "Saves/progresso.json").exists()
        motor.encerrar()
    finally:
        proj.descarregar()
        os.chdir(cwd)


@pytest.mark.gpu
def test_lote_com_varias_texturas_mantem_a_ordem(tmp_path):
    """Sprites de texturas diferentes intercalados na ordem de desenho cabem no mesmo lote (até 8
    texturas por chamada) e quem vem por último continua por cima; com mais de 8 texturas o lote
    quebra, mas a ordem não muda."""
    pytest.importorskip("OpenGL")
    from PIL import Image
    from engine2d import Sprite, Textura
    m = _motor_oculto(tamanho=(200, 100))
    try:
        cena = Cena()
        m.carregar_cena(cena)
        m.camera.x, m.camera.y = 100, 50
        cores = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0), (255, 0, 255),
                 (0, 255, 255), (128, 0, 0), (0, 128, 0), (0, 0, 128), (128, 128, 0)]
        texs = [Textura.cor_solida((*c, 255)) for c in cores]
        # esquerda: 3 texturas intercaladas A B A B A ... a última (azul... aqui: índice 2) por cima
        for i, t in enumerate([texs[0], texs[1], texs[0], texs[1], texs[2]]):
            cena.lista.adicionar(Sprite(t, 50, 50, camada=i, largura=40, altura=40))
        # direita: 10 texturas empilhadas, a última por cima
        for i, t in enumerate(texs):
            cena.lista.adicionar(Sprite(t, 150, 50, camada=i, largura=40, altura=40))
        m.passo(1 / 60)
        assert m.renderizador.stats.chamadas_desenho == 3     # 2 lotes do mundo (10 texturas > 8) + UI
        m.capturar_tela(str(tmp_path / "t.png"))
        m.passo(1 / 60)                                       # a captura sai no fim do quadro seguinte
        img = Image.open(tmp_path / "t.png").convert("RGB")
        assert img.getpixel((50, 50)) == cores[2]
        assert img.getpixel((150, 50)) == cores[9]
    finally:
        m.encerrar()
