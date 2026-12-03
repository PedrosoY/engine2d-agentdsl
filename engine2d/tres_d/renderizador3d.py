"""Renderizador 3D: cenário de blocos com câmera girável, personagens em billboards, view frustum
culling por AABB e sombras por volumes de sombra no stencil buffer.

Um quadro:
  1. CULLING: os planos do frustum saem da matriz viewproj e as AABBs dos pedaços do mundo, dos
     objetos instanciados e dos billboards são testadas de uma vez (NumPy). Só o que passa vira
     chamada de desenho.
  2. PASSADA AMBIENTE: tudo o que é visível é desenhado com a luz ambiente, gravando o z-buffer.
  3. PARA CADA LUZ (sol e lâmpadas):
       a. stencil zerado; os volumes de sombra das caixas são desenhados SÓ no stencil, com o
          stencil de duas faces: z-fail (Carmack) — face de trás que falha no z soma 1, face da frente
          que falha subtrai 1 — ou z-pass (Heidmann) — face da frente que passa soma, de trás subtrai;
       b. a cena é desenhada de novo com a contribuição daquela luz (mistura aditiva, z igual), só
          onde o stencil ficou 0 — fora de todas as sombras.
  4. Interface (texto) por cima, sem z-buffer.

Personagens são billboards cilíndricos (giram só em torno do eixo Y para encarar a câmera): ficam de
pé e de frente para o jogador, com a câmera em qualquer ângulo. Eles projetam sombra por uma caixa
"substituta" invisível, e recebem as sombras do cenário.
"""
from __future__ import annotations

import ctypes
import math
import time

import numpy as np
from OpenGL import GL

from ..shader import Shader
from ..textura import Textura
from . import matematica3d as M3
from .sombras3d import caixas_alcance_sol, volumes_de_sombra
from .voxels import FLOATS_VERTICE, gerar_atlas, malha_caixa

# --------------------------------------------------------------------------------------------------
VERTEX_CENA = """
#version 330 core
layout(location = 0) in vec3 a_pos;
layout(location = 1) in vec3 a_normal;
layout(location = 2) in vec2 a_uv;
layout(location = 3) in vec3 a_cor;
layout(location = 4) in vec3 i_desloc;    // objetos instanciados: posição da base
layout(location = 5) in vec3 i_escala;    // ... tamanho
layout(location = 6) in vec4 i_cor;       // ... cor
uniform mat4 u_viewproj;
out vec3 v_pos;
out vec3 v_normal;
out vec2 v_uv;
out vec4 v_cor;
invariant gl_Position;    // as passadas de luz têm que cair EXATAMENTE no mesmo z da ambiente
void main() {
    vec3 p = a_pos * i_escala + i_desloc;
    v_pos = p;
    v_normal = a_normal;
    v_uv = a_uv;
    v_cor = vec4(a_cor, 1.0) * i_cor;
    gl_Position = u_viewproj * vec4(p, 1.0);
}
"""

FRAGMENT_CENA = """
#version 330 core
in vec3 v_pos;
in vec3 v_normal;
in vec2 v_uv;
in vec4 v_cor;
uniform sampler2D u_textura;
uniform int u_passo;            // 0 = ambiente, 1 = soma de uma luz
uniform vec3 u_ambiente;
uniform vec3 u_ceu;             // cor da neblina
uniform vec3 u_olho;
uniform vec2 u_neblina;         // (começo, fim)
uniform vec4 u_luz;             // w = 0: direção PARA o sol;  w = 1: posição da lâmpada
uniform vec3 u_luz_cor;
uniform float u_luz_raio;
out vec4 cor_final;
void main() {
    vec4 tex = texture(u_textura, v_uv) * v_cor;
    if (tex.a < 0.5) discard;                    // recorte dos billboards (pixel art)
    float neblina = clamp((length(v_pos - u_olho) - u_neblina.x) / (u_neblina.y - u_neblina.x), 0.0, 1.0);
    bool sem_normal = dot(v_normal, v_normal) < 0.01;      // billboard: luz sem direção
    if (u_passo == 0) {
        float hemi = sem_normal ? 0.85 : 0.7 + 0.3 * v_normal.y;   // céu claro em cima, chão escuro embaixo
        cor_final = vec4(mix(tex.rgb * u_ambiente * hemi, u_ceu, neblina), 1.0);
    } else {
        vec3 L;
        float aten = 1.0;
        if (u_luz.w == 0.0) {
            L = normalize(u_luz.xyz);
        } else {
            vec3 d = u_luz.xyz - v_pos;
            float dist = length(d);
            L = d / max(dist, 1e-4);
            aten = 1.0 - smoothstep(0.0, u_luz_raio, dist);
            aten *= aten;
        }
        float difusa = sem_normal ? 0.8 : max(dot(v_normal, L), 0.0);
        cor_final = vec4(tex.rgb * u_luz_cor * difusa * aten * (1.0 - neblina), 1.0);
    }
}
"""

# Volume de sombra: w = 0 no atributo => vértice empurrado para o infinito, longe da luz.
VERTEX_VOLUME = """
#version 330 core
layout(location = 0) in vec4 a_pos;
uniform mat4 u_viewproj;
uniform vec4 u_luz;
void main() {
    vec4 p = a_pos.w > 0.5 ? vec4(a_pos.xyz, 1.0) : vec4(a_pos.xyz * u_luz.w - u_luz.xyz, 0.0);
    gl_Position = u_viewproj * p;
}
"""

FRAGMENT_VOLUME = """
#version 330 core
uniform vec4 u_cor;
out vec4 cor_final;
void main() { cor_final = u_cor; }
"""

VERTEX_LINHA = """
#version 330 core
layout(location = 0) in vec4 a_pos;
uniform mat4 u_viewproj;
void main() { gl_Position = u_viewproj * vec4(a_pos.xyz, 1.0); }
"""

VERTEX_TELA = """
#version 330 core
layout(location = 0) in vec2 a_pos;     // quad unitário 0..1
uniform vec4 u_ret;                     // (x, y, largura, altura) em NDC
out vec2 v_uv;
void main() {
    v_uv = a_pos;
    gl_Position = vec4(u_ret.xy + a_pos * u_ret.zw, 0.0, 1.0);
}
"""

FRAGMENT_TELA = """
#version 330 core
in vec2 v_uv;
uniform sampler2D u_textura;
out vec4 cor_final;
void main() { cor_final = texture(u_textura, v_uv); }
"""

FLOATS_INSTANCIA = 10        # deslocamento (3) + escala (3) + cor (4)


def _mat4(sh: Shader, nome: str, m) -> None:
    GL.glUniformMatrix4fv(sh._local(nome), 1, GL.GL_TRUE, np.ascontiguousarray(m, dtype=np.float32))


def _vec3(sh: Shader, nome: str, v) -> None:
    GL.glUniform3f(sh._local(nome), *(float(x) for x in v))


# --------------------------------------------------------------------------------------------------
class Camera3D:
    """Câmera orbital: gira (yaw) e inclina (pitch) em volta de um alvo, a uma distância."""

    def __init__(self, largura: int, altura: int):
        self.largura, self.altura = largura, altura
        self.alvo = np.array([0.0, 0.0, 0.0])
        self.distancia = 18.0
        self.yaw = 45.0          # graus, em volta do eixo Y
        self.pitch = 35.0        # graus acima do horizonte
        self.fov = 40.0
        self.perto = 0.1
        self.longe = 160.0       # distância de desenho (é o plano de fundo do culling)

    @property
    def aspecto(self) -> float:
        return self.largura / max(1, self.altura)

    def olho(self) -> np.ndarray:
        y, p = math.radians(self.yaw), math.radians(self.pitch)
        return self.alvo + self.distancia * np.array([math.cos(p) * math.sin(y), math.sin(p),
                                                      math.cos(p) * math.cos(y)])

    def view(self) -> np.ndarray:
        return M3.olhar_para(self.olho(), self.alvo)

    def view_proj(self) -> np.ndarray:
        """Para desenhar: projeção sem plano de fundo (as sombras vão até o infinito)."""
        return M3.perspectiva(self.fov, self.aspecto, self.perto, None) @ self.view()

    def view_proj_culling(self) -> np.ndarray:
        """Para o culling: a mesma pirâmide, fechada na distância de desenho."""
        return M3.perspectiva(self.fov, self.aspecto, self.perto, self.longe) @ self.view()

    def direita(self) -> np.ndarray:
        y = math.radians(self.yaw)
        return np.array([math.cos(y), 0.0, -math.sin(y)])

    def frente_plana(self) -> np.ndarray:
        y = math.radians(self.yaw)
        return np.array([-math.sin(y), 0.0, -math.cos(y)])


class Malha:
    """Malha estática na GPU (um pedaço do mundo) com a sua caixa envolvente."""

    def __init__(self, vertices: np.ndarray, indices: np.ndarray, minimo, maximo):
        self.n_indices = len(indices)
        self.minimo = np.asarray(minimo, np.float32)
        self.maximo = np.asarray(maximo, np.float32)
        self.bytes = vertices.nbytes + indices.nbytes
        self.vao = GL.glGenVertexArrays(1)
        GL.glBindVertexArray(self.vao)
        self.vbo = GL.glGenBuffers(1)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.vbo)
        GL.glBufferData(GL.GL_ARRAY_BUFFER, vertices.nbytes, np.ascontiguousarray(vertices, np.float32),
                        GL.GL_STATIC_DRAW)
        _atributos_vertice()
        self.ebo = GL.glGenBuffers(1)
        GL.glBindBuffer(GL.GL_ELEMENT_ARRAY_BUFFER, self.ebo)
        GL.glBufferData(GL.GL_ELEMENT_ARRAY_BUFFER, indices.nbytes, np.ascontiguousarray(indices, np.uint32),
                        GL.GL_STATIC_DRAW)
        GL.glBindVertexArray(0)

    def liberar(self) -> None:
        GL.glDeleteBuffers(2, [self.vbo, self.ebo])
        GL.glDeleteVertexArrays(1, [self.vao])


def _atributos_vertice():
    stride = FLOATS_VERTICE * 4
    for local, inicio, tam in ((0, 0, 3), (1, 3, 3), (2, 6, 2), (3, 8, 3)):
        GL.glEnableVertexAttribArray(local)
        GL.glVertexAttribPointer(local, tam, GL.GL_FLOAT, GL.GL_FALSE, stride, ctypes.c_void_p(inicio * 4))


def _instancia_padrao():
    """Sem buffer de instâncias, os atributos 4-6 valem o "valor atual" do OpenGL: sem deslocamento,
    escala 1 e cor branca. Assim o mesmo shader desenha malhas comuns e objetos instanciados."""
    GL.glVertexAttrib3f(4, 0.0, 0.0, 0.0)
    GL.glVertexAttrib3f(5, 1.0, 1.0, 1.0)
    GL.glVertexAttrib4f(6, 1.0, 1.0, 1.0, 1.0)


class Estatisticas3D:
    def __init__(self):
        self.zerar()

    def zerar(self):
        self.pedacos_total = self.pedacos_desenhados = 0
        self.objetos_total = self.objetos_desenhados = 0
        self.billboards_total = self.billboards_desenhados = 0
        self.triangulos = 0
        self.triangulos_sombra = 0
        self.luzes_zfail = 0             # no modo auto: luzes em que a câmera estava dentro de uma sombra
        self.volumes = 0                 # caixas que geraram volume de sombra
        self.chamadas = 0
        self.luzes = 0
        self.ms_culling = 0.0
        self.ms_sombra_cpu = 0.0


class Renderizador3D:
    MODOS_SOMBRA = ("auto", "zfail", "zpass", "nenhuma")

    def __init__(self, largura: int, altura: int, atlas_mundo: np.ndarray | None = None):
        self.largura, self.altura = largura, altura
        self.culling = True
        self.culling_volumes = True       # descarta volumes de sombra que não alcançam a tela
        self.modo_sombra = "auto"        # auto: z-pass se a câmera está fora das sombras, senão z-fail
        self.frustum_congelado = None     # viewproj guardada (tecla F no demo): mostra o recorte
        self.ambiente = (0.42, 0.45, 0.55)
        self.cor_ceu = (0.55, 0.75, 0.95)
        self.neblina = (70.0, 150.0)
        self.sol = {"direcao": (0.45, 0.8, 0.35), "cor": (1.0, 0.95, 0.85), "sombras": True}
        self.luzes: list[dict] = []
        self.stats = Estatisticas3D()

        self.shader = Shader(VERTEX_CENA, FRAGMENT_CENA)
        self.shader_volume = Shader(VERTEX_VOLUME, FRAGMENT_VOLUME)
        self.shader_linha = Shader(VERTEX_LINHA, FRAGMENT_VOLUME)
        self.shader_tela = Shader(VERTEX_TELA, FRAGMENT_TELA)

        self.textura_mundo = Textura(atlas_mundo if atlas_mundo is not None else gerar_atlas(),
                                     nome="atlas_mundo", filtro_suave=False)
        self.textura_billboards = None

        self.malhas: list[Malha] = []
        self._aabb_malhas = None

        # objetos instanciados (caixas, pilares, postes...)
        verts, idx = malha_caixa(tile=10)
        self.caixa = Malha(verts, idx, (-0.5, 0, -0.5), (0.5, 1, 0.5))
        GL.glBindVertexArray(self.caixa.vao)
        self.vbo_instancias = GL.glGenBuffers(1)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.vbo_instancias)
        stride = FLOATS_INSTANCIA * 4
        for local, inicio, tam in ((4, 0, 3), (5, 3, 3), (6, 6, 4)):
            GL.glEnableVertexAttribArray(local)
            GL.glVertexAttribPointer(local, tam, GL.GL_FLOAT, GL.GL_FALSE, stride, ctypes.c_void_p(inicio * 4))
            GL.glVertexAttribDivisor(local, 1)
        GL.glBindVertexArray(0)
        self._cap_instancias = 0
        self.objetos = np.zeros((0, FLOATS_INSTANCIA), np.float32)

        # billboards (um buffer que muda todo quadro)
        self.vao_bill, self.vbo_bill = self._buffer_dinamico(FLOATS_VERTICE, _atributos_vertice)
        self.billboards = None            # dict com arrays: pos, tam, uv, espelhar
        self._cap_bill = 0

        # volumes de sombra e linhas: vec4 por vértice
        def attr_vec4():
            GL.glEnableVertexAttribArray(0)
            GL.glVertexAttribPointer(0, 4, GL.GL_FLOAT, GL.GL_FALSE, 16, ctypes.c_void_p(0))
        self.vao_volume, self.vbo_volume = self._buffer_dinamico(4, attr_vec4)
        self._cap_volume = 0

        # quad da tela (interface)
        self.vao_tela = GL.glGenVertexArrays(1)
        GL.glBindVertexArray(self.vao_tela)
        self.vbo_tela = GL.glGenBuffers(1)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.vbo_tela)
        quad = np.array([0, 0, 1, 0, 1, 1, 0, 0, 1, 1, 0, 1], np.float32)
        GL.glBufferData(GL.GL_ARRAY_BUFFER, quad.nbytes, quad, GL.GL_STATIC_DRAW)
        GL.glEnableVertexAttribArray(0)
        GL.glVertexAttribPointer(0, 2, GL.GL_FLOAT, GL.GL_FALSE, 8, ctypes.c_void_p(0))
        GL.glBindVertexArray(0)

        # quem projeta sombra: caixas fixas (cenário) e caixas que mudam a cada quadro (personagens)
        self.caixas_sombra = np.zeros((0, 6), np.float32)
        self.caixas_sombra_dinamicas = np.zeros((0, 6), np.float32)

    @staticmethod
    def _buffer_dinamico(floats, atributos):
        vao = GL.glGenVertexArrays(1)
        GL.glBindVertexArray(vao)
        vbo = GL.glGenBuffers(1)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, vbo)
        atributos()
        GL.glBindVertexArray(0)
        return vao, vbo

    # --- montagem da cena ---------------------------------------------------------------------
    def carregar_mundo(self, mundo) -> None:
        """Cria uma malha por pedaço do MundoVoxel e as caixas de sombra do cenário."""
        for m in self.malhas:
            m.liberar()
        self.malhas = [Malha(v, i, mn, mx) for _, _, v, i, mn, mx in mundo.pedacos()]
        self._aabb_malhas = None
        caixas = mundo.caixas_sombra()
        self.caixas_sombra = caixas

    def adicionar_malha(self, vertices, indices, minimo, maximo) -> Malha:
        m = Malha(vertices, indices, minimo, maximo)
        self.malhas.append(m)
        self._aabb_malhas = None
        return m

    def definir_objetos(self, base: np.ndarray, tamanho: np.ndarray, cor: np.ndarray | None = None) -> None:
        """Objetos instanciados (uma caixa por linha): base = centro do chão (N, 3), tamanho (N, 3)."""
        base = np.asarray(base, np.float32).reshape(-1, 3)
        tamanho = np.asarray(tamanho, np.float32).reshape(-1, 3)
        n = len(base)
        d = np.empty((n, FLOATS_INSTANCIA), np.float32)
        d[:, 0:3], d[:, 3:6] = base, tamanho
        d[:, 6:10] = 1.0 if cor is None else np.asarray(cor, np.float32).reshape(-1, 4)
        self.objetos = d

    def aabbs_objetos(self):
        b, t = self.objetos[:, 0:3], self.objetos[:, 3:6]
        mn = b - t * np.array([0.5, 0.0, 0.5], np.float32)
        return mn, mn + t

    def definir_billboards(self, pos, tamanho, uv, espelhar=None, cor=None) -> None:
        """pos = pés de cada personagem (N, 3); tamanho = (largura, altura); uv = (u0, v0, u1, v1);
        cor = (r, g, b) que multiplica a imagem (piscar ao levar dano, desbotar quem caiu)."""
        pos = np.asarray(pos, np.float32).reshape(-1, 3)
        self.billboards = {
            "pos": pos,
            "tam": np.asarray(tamanho, np.float32).reshape(-1, 2),
            "uv": np.asarray(uv, np.float32).reshape(-1, 4),
            "espelhar": (np.zeros(len(pos), bool) if espelhar is None else np.asarray(espelhar, bool)),
            "cor": (np.ones((len(pos), 3), np.float32) if cor is None
                    else np.asarray(cor, np.float32).reshape(-1, 3)),
        }

    def redimensionar(self, largura: int, altura: int) -> None:
        self.largura, self.altura = largura, altura

    @property
    def bytes_vram(self) -> int:
        """Memória ocupada pelos buffers e texturas da cena na GPU (estimativa pelos tamanhos)."""
        total = sum(m.bytes for m in self.malhas) + self.caixa.bytes
        total += self._cap_instancias * FLOATS_INSTANCIA * 4
        total += self._cap_bill * 6 * FLOATS_VERTICE * 4 + self._cap_volume * 16
        total += self.textura_mundo.bytes_vram
        if self.textura_billboards is not None:
            total += self.textura_billboards.bytes_vram
        return total

    # --- culling ---------------------------------------------------------------------------------
    def _aabbs_malhas(self):
        if self._aabb_malhas is None:
            if self.malhas:
                self._aabb_malhas = (np.stack([m.minimo for m in self.malhas]),
                                     np.stack([m.maximo for m in self.malhas]))
            else:
                self._aabb_malhas = (np.zeros((0, 3), np.float32), np.zeros((0, 3), np.float32))
        return self._aabb_malhas

    def _visiveis(self, planos, mn, mx):
        if planos is None or not len(mn):
            return np.ones(len(mn), bool)
        return M3.aabbs_visiveis(planos, mn, mx)

    def _vertices_billboards(self, camera, mascara):
        b = self.billboards
        pos, tam, uv, esp = b["pos"][mascara], b["tam"][mascara], b["uv"][mascara], b["espelhar"][mascara]
        n = len(pos)
        direita = camera.direita().astype(np.float32)
        cx = np.array([-0.5, 0.5, 0.5, -0.5, 0.5, -0.5], np.float32)      # 2 triângulos (0,1,2) (0,2,3)
        cy = np.array([0, 0, 1, 0, 1, 1], np.float32)
        v = np.zeros((n, 6, FLOATS_VERTICE), np.float32)
        v[:, :, 0:3] = (pos[:, None, :] + direita[None, None, :] * (cx[None, :, None] * tam[:, 0, None, None]))
        v[:, :, 1] += cy[None, :] * tam[:, 1, None]
        u0 = np.where(esp, uv[:, 2], uv[:, 0])
        u1 = np.where(esp, uv[:, 0], uv[:, 2])
        fx = cx + 0.5
        v[:, :, 6] = u0[:, None] + fx[None, :] * (u1 - u0)[:, None]
        v[:, :, 7] = uv[:, 1, None] + cy[None, :] * (uv[:, 3] - uv[:, 1])[:, None]
        v[:, :, 8:11] = b["cor"][mascara][:, None, :]   # normal (3:6) fica zero: "sem normal"
        return v.reshape(-1, FLOATS_VERTICE)

    # --- desenho -----------------------------------------------------------------------------------
    def desenhar(self, camera: Camera3D) -> None:
        st = self.stats
        st.zerar()
        t0 = time.perf_counter()
        vp = camera.view_proj()
        vp_cull = self.frustum_congelado if self.frustum_congelado is not None else camera.view_proj_culling()
        planos = M3.planos_frustum(vp_cull) if self.culling else None

        mn, mx = self._aabbs_malhas()
        vis_malhas = self._visiveis(planos, mn, mx)
        st.pedacos_total, st.pedacos_desenhados = len(mn), int(vis_malhas.sum())
        malhas = [m for m, v in zip(self.malhas, vis_malhas) if v]

        objetos = self.objetos
        st.objetos_total = len(objetos)
        if len(objetos) and planos is not None:
            omn, omx = self.aabbs_objetos()
            objetos = objetos[self._visiveis(planos, omn, omx)]
        st.objetos_desenhados = len(objetos)
        n_obj = len(objetos)
        if n_obj:
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.vbo_instancias)
            if n_obj > self._cap_instancias:
                self._cap_instancias = max(n_obj, int(self._cap_instancias * 1.5), 256)
                GL.glBufferData(GL.GL_ARRAY_BUFFER, self._cap_instancias * FLOATS_INSTANCIA * 4, None,
                                GL.GL_DYNAMIC_DRAW)
            GL.glBufferSubData(GL.GL_ARRAY_BUFFER, 0, objetos.nbytes, np.ascontiguousarray(objetos))

        n_bill = 0
        if self.billboards is not None and len(self.billboards["pos"]):
            b = self.billboards
            st.billboards_total = len(b["pos"])
            bmn = b["pos"] - np.stack([b["tam"][:, 0] / 2, np.zeros(len(b["pos"])), b["tam"][:, 0] / 2], 1)
            bmx = b["pos"] + np.stack([b["tam"][:, 0] / 2, b["tam"][:, 1], b["tam"][:, 0] / 2], 1)
            vis_b = self._visiveis(planos, bmn, bmx)
            n_bill = int(vis_b.sum())
            if n_bill:
                vb = self._vertices_billboards(camera, vis_b)
                GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.vbo_bill)
                if n_bill > self._cap_bill:
                    self._cap_bill = max(n_bill, int(self._cap_bill * 1.5), 64)
                    GL.glBufferData(GL.GL_ARRAY_BUFFER, self._cap_bill * 6 * FLOATS_VERTICE * 4, None,
                                    GL.GL_DYNAMIC_DRAW)
                GL.glBufferSubData(GL.GL_ARRAY_BUFFER, 0, vb.nbytes, vb)
        st.billboards_desenhados = n_bill
        st.ms_culling = (time.perf_counter() - t0) * 1000

        cena = (malhas, n_obj, n_bill)
        olho = camera.olho()

        # --- 2. passada ambiente (grava o z-buffer) ---------------------------------------------
        GL.glViewport(0, 0, self.largura, self.altura)
        GL.glClearColor(*self.cor_ceu, 1.0)
        GL.glClearStencil(0)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glClear(GL.GL_COLOR_BUFFER_BIT | GL.GL_DEPTH_BUFFER_BIT | GL.GL_STENCIL_BUFFER_BIT)
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glDepthFunc(GL.GL_LESS)
        GL.glDisable(GL.GL_BLEND)
        GL.glDisable(GL.GL_STENCIL_TEST)
        sh = self.shader
        sh.usar()
        _mat4(sh, "u_viewproj", vp)
        sh.int("u_textura", 0)
        sh.int("u_passo", 0)
        _vec3(sh, "u_ambiente", self.ambiente)
        _vec3(sh, "u_ceu", self.cor_ceu)
        _vec3(sh, "u_olho", olho)
        sh.vec2("u_neblina", self.neblina)
        self._desenhar_cena(cena, mundo=True, personagens=True, contar=True)

        # --- 3. uma passada por luz, com volumes de sombra no stencil ------------------------------
        luzes = []
        if self.sol is not None:
            d = np.asarray(self.sol["direcao"], np.float64)
            d = d / np.linalg.norm(d)
            luzes.append(((d[0], d[1], d[2], 0.0), self.sol["cor"], 1.0, self.sol.get("sombras", True)))
        for luz in self.luzes:
            p, r = luz["pos"], luz["raio"]
            if planos is not None:
                caixa_min = np.array([[p[0] - r, p[1] - r, p[2] - r]])
                caixa_max = np.array([[p[0] + r, p[1] + r, p[2] + r]])
                if not M3.aabbs_visiveis(planos, caixa_min, caixa_max)[0]:
                    continue                                   # a lâmpada não ilumina nada da tela
            luzes.append(((p[0], p[1], p[2], 1.0), luz["cor"], r, luz.get("sombras", False)))

        for vec_luz, cor, raio, com_sombra in luzes:
            com_sombra = com_sombra and self.modo_sombra != "nenhuma"
            st.luzes += 1
            cena_luz = cena
            if vec_luz[3] == 1.0 and malhas:
                # lâmpada: só os pedaços que cruzam a esfera de alcance dela recebem esta passada
                c = np.asarray(vec_luz[:3], np.float32)
                pmn = np.stack([m.minimo for m in malhas])
                pmx = np.stack([m.maximo for m in malhas])
                alcance = np.linalg.norm(np.clip(c, pmn, pmx) - c, axis=1) < raio
                cena_luz = ([m for m, a in zip(malhas, alcance) if a], n_obj, n_bill)
            if com_sombra:
                GL.glClear(GL.GL_STENCIL_BUFFER_BIT)
                zfail = self._usar_zfail(vec_luz, olho)
                st.luzes_zfail += zfail
                self._marcar_volumes(self.caixas_sombra, vec_luz, raio, vp, planos, zfail)
            self._estado_luz(com_sombra)
            sh.usar()
            sh.int("u_passo", 1)
            GL.glUniform4f(sh._local("u_luz"), *(float(v) for v in vec_luz))
            _vec3(sh, "u_luz_cor", cor)
            sh.float("u_luz_raio", float(raio))
            # personagens primeiro: recebem a sombra do cenário, mas não a da própria caixa substituta
            self._desenhar_cena(cena_luz, mundo=False, personagens=True)
            if com_sombra and len(self.caixas_sombra_dinamicas):
                self._marcar_volumes(self.caixas_sombra_dinamicas, vec_luz, raio, vp, planos, zfail)
                self._estado_luz(True)
                sh.usar()
            self._desenhar_cena(cena_luz, mundo=True, personagens=False)

        GL.glDisable(GL.GL_STENCIL_TEST)
        GL.glDisable(GL.GL_BLEND)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glDepthFunc(GL.GL_LESS)

        if self.frustum_congelado is not None:
            self._desenhar_frustum(self.frustum_congelado, vp)

    def _desenhar_cena(self, cena, mundo: bool, personagens: bool, contar: bool = False):
        malhas, n_obj, n_bill = cena
        st = self.stats
        GL.glActiveTexture(GL.GL_TEXTURE0)
        if mundo:
            GL.glEnable(GL.GL_CULL_FACE)
            GL.glBindTexture(GL.GL_TEXTURE_2D, self.textura_mundo.id)
            for m in malhas:
                GL.glBindVertexArray(m.vao)
                _instancia_padrao()
                GL.glDrawElements(GL.GL_TRIANGLES, m.n_indices, GL.GL_UNSIGNED_INT, None)
                st.chamadas += 1
                if contar:
                    st.triangulos += m.n_indices // 3
            if n_obj:
                GL.glBindVertexArray(self.caixa.vao)
                GL.glDrawElementsInstanced(GL.GL_TRIANGLES, self.caixa.n_indices, GL.GL_UNSIGNED_INT, None, n_obj)
                st.chamadas += 1
                if contar:
                    st.triangulos += self.caixa.n_indices // 3 * n_obj
            GL.glDisable(GL.GL_CULL_FACE)
        if personagens and n_bill and self.textura_billboards is not None:
            GL.glBindTexture(GL.GL_TEXTURE_2D, self.textura_billboards.id)
            GL.glBindVertexArray(self.vao_bill)
            _instancia_padrao()
            GL.glDrawArrays(GL.GL_TRIANGLES, 0, n_bill * 6)
            st.chamadas += 1
            if contar:
                st.triangulos += n_bill * 2
        GL.glBindVertexArray(0)

    def _estado_luz(self, com_sombra: bool):
        GL.glColorMask(GL.GL_TRUE, GL.GL_TRUE, GL.GL_TRUE, GL.GL_TRUE)
        GL.glDepthMask(GL.GL_FALSE)
        GL.glDepthFunc(GL.GL_LEQUAL)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_ONE, GL.GL_ONE)            # as luzes se somam
        GL.glDisable(GL.GL_POLYGON_OFFSET_FILL)
        if com_sombra:
            GL.glEnable(GL.GL_STENCIL_TEST)
            GL.glStencilFunc(GL.GL_EQUAL, 0, 0xFF)       # só fora de todos os volumes
            GL.glStencilOp(GL.GL_KEEP, GL.GL_KEEP, GL.GL_KEEP)
        else:
            GL.glDisable(GL.GL_STENCIL_TEST)

    def _usar_zfail(self, vec_luz, olho) -> bool:
        """z-pass só dá certo com a câmera FORA de todos os volumes de sombra. No modo auto, testa se
        o segmento câmera → luz atravessa alguma caixa (inflada pelo plano perto): se não atravessa,
        a câmera está na luz e o z-pass, mais barato (não precisa das tampas), é exato."""
        if self.modo_sombra != "auto":
            return self.modo_sombra == "zfail"
        caixas = self.caixas_sombra
        if len(self.caixas_sombra_dinamicas):
            caixas = np.concatenate([caixas, self.caixas_sombra_dinamicas])
        if not len(caixas):
            return False
        o = np.asarray(olho, np.float64)
        if vec_luz[3] == 0.0:
            d = np.asarray(vec_luz[:3], np.float64) * 1e4        # até "o sol"
        else:
            d = np.asarray(vec_luz[:3], np.float64) - o
        folga = 0.4     # o retângulo do plano perto (0,1) cabe nessa margem com folga
        return bool(segmento_cruza_caixas(o, d, caixas[:, 0:3] - folga, caixas[:, 3:6] + folga).any())

    def _marcar_volumes(self, caixas, vec_luz, raio, vp, planos, zfail=True):
        """Desenha os volumes de sombra só no stencil (contagem de entradas e saídas)."""
        if not len(caixas):
            return
        t0 = time.perf_counter()
        mn, mx = caixas[:, 0:3], caixas[:, 3:6]
        if vec_luz[3] == 1.0:
            # lâmpada: só as caixas dentro do alcance dela projetam sombra que importa
            c = np.asarray(vec_luz[:3], np.float32)
            perto = np.linalg.norm(np.clip(c, mn, mx) - c, axis=1) < raio
            mn, mx = mn[perto], mx[perto]
        elif self.culling_volumes and planos is not None:
            emn, emx = caixas_alcance_sol(mn, mx, vec_luz)
            vis = M3.aabbs_visiveis(planos, emn, emx)
            mn, mx = mn[vis], mx[vis]
        tri = volumes_de_sombra(mn, mx, vec_luz, tampas=zfail)
        self.stats.ms_sombra_cpu += (time.perf_counter() - t0) * 1000
        self.stats.volumes += len(mn)
        if not len(tri):
            return
        self.stats.triangulos_sombra += len(tri) // 3

        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.vbo_volume)
        if len(tri) > self._cap_volume:
            self._cap_volume = max(len(tri), int(self._cap_volume * 1.5), 1024)
            GL.glBufferData(GL.GL_ARRAY_BUFFER, self._cap_volume * 16, None, GL.GL_STREAM_DRAW)
        GL.glBufferSubData(GL.GL_ARRAY_BUFFER, 0, tri.nbytes, tri)

        GL.glColorMask(GL.GL_FALSE, GL.GL_FALSE, GL.GL_FALSE, GL.GL_FALSE)
        GL.glDepthMask(GL.GL_FALSE)
        GL.glDepthFunc(GL.GL_LESS)
        GL.glDisable(GL.GL_BLEND)
        GL.glDisable(GL.GL_CULL_FACE)                   # frente e costas no mesmo desenho
        GL.glEnable(GL.GL_STENCIL_TEST)
        GL.glStencilFunc(GL.GL_ALWAYS, 0, 0xFF)
        # empurra os volumes um tiquinho para longe: as tampas coincidem com as faces acesas do
        # cenário e, sem isso, o arredondamento do z faria manchas de sombra nelas
        GL.glEnable(GL.GL_POLYGON_OFFSET_FILL)
        GL.glPolygonOffset(1.0, 2.0)
        if zfail:
            GL.glStencilOpSeparate(GL.GL_BACK, GL.GL_KEEP, GL.GL_INCR_WRAP, GL.GL_KEEP)
            GL.glStencilOpSeparate(GL.GL_FRONT, GL.GL_KEEP, GL.GL_DECR_WRAP, GL.GL_KEEP)
        else:
            GL.glStencilOpSeparate(GL.GL_FRONT, GL.GL_KEEP, GL.GL_KEEP, GL.GL_INCR_WRAP)
            GL.glStencilOpSeparate(GL.GL_BACK, GL.GL_KEEP, GL.GL_KEEP, GL.GL_DECR_WRAP)
        sv = self.shader_volume
        sv.usar()
        _mat4(sv, "u_viewproj", vp)
        GL.glUniform4f(sv._local("u_luz"), *(float(v) for v in vec_luz))
        GL.glBindVertexArray(self.vao_volume)
        GL.glDrawArrays(GL.GL_TRIANGLES, 0, len(tri))
        GL.glBindVertexArray(0)
        self.stats.chamadas += 1
        GL.glDisable(GL.GL_POLYGON_OFFSET_FILL)
        GL.glColorMask(GL.GL_TRUE, GL.GL_TRUE, GL.GL_TRUE, GL.GL_TRUE)

    def _desenhar_frustum(self, vp_congelado, vp):
        """As 12 arestas do frustum congelado (para ver o que ficou de fora)."""
        c = M3.cantos_frustum(vp_congelado)
        pares = [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)]
        pts = np.array([c[i] for par in pares for i in par], np.float32)
        linhas = np.ones((len(pts), 4), np.float32)
        linhas[:, :3] = pts
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.vbo_volume)
        if len(linhas) > self._cap_volume:
            self._cap_volume = max(len(linhas), 1024)
            GL.glBufferData(GL.GL_ARRAY_BUFFER, self._cap_volume * 16, None, GL.GL_STREAM_DRAW)
        GL.glBufferSubData(GL.GL_ARRAY_BUFFER, 0, linhas.nbytes, linhas)
        GL.glDisable(GL.GL_DEPTH_TEST)
        sl = self.shader_linha
        sl.usar()
        _mat4(sl, "u_viewproj", vp)
        sl.vec4("u_cor", (1.0, 0.9, 0.1, 1.0))
        GL.glBindVertexArray(self.vao_volume)
        GL.glDrawArrays(GL.GL_LINES, 0, len(linhas))
        GL.glBindVertexArray(0)
        GL.glEnable(GL.GL_DEPTH_TEST)

    def desenhar_textura_tela(self, textura: Textura, x: int, y_topo: int, w: int | None = None,
                              h: int | None = None) -> None:
        """Desenha uma textura (texto da interface) em pixels, a partir do canto de cima à esquerda
        (``w``/``h`` esticam a imagem; sem eles, ela sai no tamanho original)."""
        w = textura.largura if w is None else w
        h = textura.altura if h is None else h
        nx = 2 * x / self.largura - 1
        ny = 1 - 2 * (y_topo + h) / self.altura
        GL.glDisable(GL.GL_DEPTH_TEST)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        st = self.shader_tela
        st.usar()
        st.int("u_textura", 0)
        st.vec4("u_ret", (nx, ny, 2 * w / self.largura, 2 * h / self.altura))
        GL.glActiveTexture(GL.GL_TEXTURE0)
        GL.glBindTexture(GL.GL_TEXTURE_2D, textura.id)
        GL.glBindVertexArray(self.vao_tela)
        GL.glDrawArrays(GL.GL_TRIANGLES, 0, 6)
        GL.glBindVertexArray(0)
        GL.glDisable(GL.GL_BLEND)
        GL.glEnable(GL.GL_DEPTH_TEST)


def segmento_cruza_caixas(origem, direcao, minimos, maximos) -> np.ndarray:
    """Teste das placas (slab test) do segmento origem + t·direcao, t em [0, 1], contra N caixas."""
    with np.errstate(divide="ignore", invalid="ignore"):
        inv = 1.0 / np.where(np.abs(direcao) < 1e-12, 1e-12, direcao)
        t1 = (minimos - origem) * inv
        t2 = (maximos - origem) * inv
    t_entra = np.minimum(t1, t2).max(axis=1)
    t_sai = np.maximum(t1, t2).min(axis=1)
    return (t_entra <= t_sai) & (t_sai >= 0) & (t_entra <= 1)
