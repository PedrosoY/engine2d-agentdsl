"""Gera as figuras do modo 3D para o artigo (artigos/computacao_grafica/figuras/3d_*.png).

    python figuras_3d.py
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))

import demo_3d  # noqa: E402
from engine2d.tres_d.voxels import MundoVoxel  # noqa: E402

FIG = RAIZ / "artigos/computacao_grafica/figuras"


def quadro(jogo, n=20):
    for i in range(n):
        jogo.atualizar(1 / 60, _SemTeclas(), [])
        jogo.desenhar(apresentar=i < n - 1)     # o último fica no buffer para ser lido
    return Image.fromarray(jogo.janela.ler_pixels().copy())


class _SemTeclas:
    def __getitem__(self, k):
        return False


def rotulo(img, texto):
    d = ImageDraw.Draw(img)
    try:
        fonte = ImageFont.truetype("arialbd.ttf", 26)
    except OSError:
        fonte = ImageFont.load_default()
    d.rectangle((0, 0, img.width, 40), fill=(15, 18, 28))
    d.text((12, 6), texto, fill=(255, 255, 255), font=fonte)
    return img


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    jogo = demo_3d.Jogo(visivel=False)
    jogo.mostrar_painel = False
    cam = jogo.cam

    # 1. o demo de dia, câmera um pouco mais longe
    cam.distancia = 22
    jogo.mensagem, jogo.tempo_msg = "", 0
    quadro(jogo).save(FIG / "3d_demo.png")

    # 2. a mesma vista à noite: lâmpadas com sombra
    jogo.noite = True
    jogo.jogador.p = np.array(jogo.info["lampadas"][0]) + (1.5, -1.6, 2.5)
    jogo.jogador.vy = 0
    cam.alvo = jogo.jogador.p + (0, 1, 0)
    cam.distancia, cam.pitch = 14, 40
    quadro(jogo, 30).save(FIG / "3d_noite.png")
    jogo.noite = False

    # 3. frustum congelado visto de cima: os pedaços fora da pirâmide não são desenhados
    cam.alvo, cam.distancia, cam.pitch = np.array([14.0, 12.0, 36.0]), 8, 25
    jogo.yaw_alvo = cam.yaw = 260
    cam.longe, cam.fov = 34, 34           # distância de desenho curta, para o recorte aparecer bem
    jogo.r.frustum_congelado = cam.view_proj_culling()
    cam.longe, cam.fov = 160, 40
    cam.alvo, cam.distancia, cam.pitch = np.array([32.0, 12.0, 32.0]), 75, 75
    jogo.yaw_alvo = cam.yaw = 200
    jogo.desenhar(apresentar=False)
    img = Image.fromarray(jogo.janela.ler_pixels().copy())
    st = jogo.r.stats
    rotulo(img, f"frustum congelado: {st.pedacos_desenhados} de {st.pedacos_total} pedaços desenhados").save(
        FIG / "3d_frustum.png")
    jogo.r.frustum_congelado = None

    # 4. câmera DENTRO da sombra: z-pass erra, z-fail acerta
    r = jogo.r
    b = np.zeros((24, 5, 24), np.uint8)
    b[:, 0:3, :] = 1
    for m in r.malhas:
        m.liberar()
    r.malhas, r._aabb_malhas = [], None
    r.carregar_mundo(MundoVoxel(b))
    r.definir_objetos([(12, 6, 12)], [(4, 1, 4)])
    r.caixas_sombra = np.array([[10, 6, 10, 14, 7, 14]], np.float32)
    r.caixas_sombra_dinamicas = np.zeros((0, 6), np.float32)
    r.billboards = None
    r.sol = {"direcao": (1, 1, 0), "cor": (1, 0.95, 0.85), "sombras": True}
    r.ambiente, r.neblina = (0.35, 0.38, 0.5), (500, 600)
    imgs = []
    for nome, alvo, dist, yaw, pitch in (("câmera fora da sombra", (8.0, 4.0, 11.0), 16, -60, 30),
                                         ("câmera dentro da sombra", (6.0, 3.0, 12.0), 3.0, 90, 30)):
        cam.alvo, cam.distancia, cam.yaw, cam.pitch = np.array(alvo), dist, yaw, pitch
        for modo in ("zpass", "zfail"):
            r.modo_sombra = modo
            r.desenhar(cam)
            im = Image.fromarray(jogo.janela.ler_pixels().copy()).resize((640, 360))
            imgs.append(rotulo(im, f"{'z-pass' if modo == 'zpass' else 'z-fail'}: {nome}"))
    grade = Image.new("RGB", (1280, 720))
    for i, im in enumerate(imgs):
        grade.paste(im, ((i % 2) * 640, (i // 2) * 360))
    grade.save(FIG / "3d_zpass_zfail.png")
    jogo.janela.encerrar()
    print("ok:", FIG)


if __name__ == "__main__":
    main()
