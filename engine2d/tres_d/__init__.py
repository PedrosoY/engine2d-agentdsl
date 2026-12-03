"""Modo 3D da engine: cenário de blocos em 3D com câmera girável e personagens 2D em billboards.

    from engine2d.tres_d import Janela3D, MundoVoxel

* ``matematica3d``: matrizes 4x4, perspectiva (também com o plano de fundo no infinito), planos do
  frustum e o teste das AABBs (FORA / CRUZA / DENTRO) de muitas caixas de uma vez;
* ``voxels``: mundo de blocos dividido em pedaços, malhas sem faces escondidas, atlas de texturas e
  a decomposição dos blocos em caixas que projetam sombra;
* ``sombras3d``: arestas de silhueta e volumes de sombra das caixas (z-pass e z-fail);
* ``renderizador3d``: câmera orbital, culling, passadas de luz com stencil e billboards;
* ``janela3d``: janela OpenGL 3.3 com z-buffer e stencil.

As partes que não abrem janela (matemática, voxels, sombras) funcionam sem GPU, como no 2D.
"""
from .matematica3d import CRUZA, DENTRO, FORA, aabbs_visiveis, classificar_aabbs, planos_frustum  # noqa: F401
from .voxels import MundoVoxel  # noqa: F401


def __getattr__(nome):
    if nome == "Janela3D":
        from .janela3d import Janela3D
        return Janela3D
    if nome in ("Renderizador3D", "Camera3D"):
        from . import renderizador3d
        return getattr(renderizador3d, nome)
    raise AttributeError(nome)
