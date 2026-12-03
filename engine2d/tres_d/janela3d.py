"""Janela com contexto OpenGL 3.3 (z-buffer de 24 bits e stencil de 8 bits) para o modo 3D."""
from __future__ import annotations

import os

import numpy as np
import pygame
from OpenGL import GL

from ..textura import Textura
from .renderizador3d import Camera3D, Renderizador3D


class Janela3D:
    def __init__(self, largura: int = 1280, altura: int = 720, titulo: str = "Engine2D — modo 3D",
                 visivel: bool = True, vsync: bool = True, tela_cheia: bool = False):
        """``tela_cheia``: a janela ocupa o monitor inteiro (sem borda); o 3D é desenhado na resolução do
        monitor e a interface (``ui``, sempre largura x altura) é esticada por cima."""
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        pygame.init()
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)
        pygame.display.gl_set_attribute(pygame.GL_DEPTH_SIZE, 24)
        pygame.display.gl_set_attribute(pygame.GL_STENCIL_SIZE, 8)      # os volumes de sombra contam aqui
        flags = pygame.OPENGL | pygame.DOUBLEBUF
        if not visivel:
            flags |= pygame.HIDDEN
        self.ui_largura, self.ui_altura = largura, altura
        if tela_cheia and visivel:
            info = pygame.display.Info()
            largura, altura = info.current_w, info.current_h
            os.environ["SDL_VIDEO_WINDOW_POS"] = "0,0"
            flags |= pygame.NOFRAME
        pygame.display.set_mode((largura, altura), flags, vsync=1 if vsync else 0)
        pygame.display.set_caption(titulo)
        self.largura, self.altura = largura, altura
        # interface desenhada com o pygame numa superfície e enviada como textura a cada quadro
        self.ui = pygame.Surface((self.ui_largura, self.ui_altura), pygame.SRCALPHA)
        self._tex_ui = None
        self.bits_stencil = int(GL.glGetFramebufferAttachmentParameteriv(
            GL.GL_FRAMEBUFFER, GL.GL_STENCIL, GL.GL_FRAMEBUFFER_ATTACHMENT_STENCIL_SIZE))
        self.renderizador = Renderizador3D(largura, altura)
        self.camera = Camera3D(largura, altura)
        self.info_gl = GL.glGetString(GL.GL_RENDERER).decode(errors="ignore")
        self._fonte = None
        self._textos: dict[int, tuple[str, Textura]] = {}

    def texto(self, slot: int, texto: str, x: int, y: int, tamanho: int = 18) -> None:
        """Desenha linhas de texto na tela (a textura só é refeita quando o texto muda)."""
        if self._fonte is None:
            pygame.font.init()
            self._fonte = pygame.font.SysFont("consolas", tamanho)
        anterior = self._textos.get(slot)
        if anterior is None or anterior[0] != texto:
            linhas = texto.split("\n")
            imgs = [self._fonte.render(l, True, (255, 255, 255)) for l in linhas]
            w = max(1, max(i.get_width() for i in imgs)) + 12
            h = sum(i.get_height() for i in imgs) + 8
            surf = pygame.Surface((w, h), pygame.SRCALPHA)
            surf.fill((10, 14, 24, 160))
            yy = 4
            for i, l in zip(imgs, linhas):
                sombra = self._fonte.render(l, True, (0, 0, 0))
                surf.blit(sombra, (7, yy + 1))
                surf.blit(i, (6, yy))
                yy += i.get_height()
            px = np.frombuffer(pygame.image.tostring(surf, "RGBA", True), np.uint8).reshape(h, w, 4)
            if anterior is None:
                tex = Textura(px, nome=f"texto{slot}", filtro_suave=False)
            else:
                tex = anterior[1]
                tex.atualizar(px)
            self._textos[slot] = (texto, tex)
        self.renderizador.desenhar_textura_tela(self._textos[slot][1], x, y)

    def desenhar_ui(self) -> None:
        """Envia a superfície ``ui`` para a GPU e desenha por cima da tela inteira."""
        px = pygame.image.tostring(self.ui, "RGBA", True)
        if self._tex_ui is None:
            self._tex_ui = Textura(np.zeros((self.ui_altura, self.ui_largura, 4), np.uint8), nome="ui",
                                   filtro_suave=True)
        GL.glBindTexture(GL.GL_TEXTURE_2D, self._tex_ui.id)
        GL.glPixelStorei(GL.GL_UNPACK_ALIGNMENT, 1)
        GL.glTexSubImage2D(GL.GL_TEXTURE_2D, 0, 0, 0, self.ui_largura, self.ui_altura, GL.GL_RGBA,
                           GL.GL_UNSIGNED_BYTE, px)
        self.renderizador.desenhar_textura_tela(self._tex_ui, 0, 0, self.largura, self.altura)

    def ler_pixels(self) -> np.ndarray:
        """Imagem da tela (altura, largura, 3), linha 0 em cima."""
        GL.glPixelStorei(GL.GL_PACK_ALIGNMENT, 1)
        dados = GL.glReadPixels(0, 0, self.largura, self.altura, GL.GL_RGB, GL.GL_UNSIGNED_BYTE)
        return np.frombuffer(dados, np.uint8).reshape(self.altura, self.largura, 3)[::-1]

    def capturar(self, caminho) -> None:
        from PIL import Image
        Image.fromarray(self.ler_pixels()).save(caminho)

    def apresentar(self) -> None:
        pygame.display.flip()

    def encerrar(self) -> None:
        pygame.quit()
