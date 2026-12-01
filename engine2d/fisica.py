"""Física 2D simples: gravidade, integração de velocidade, detecção e resposta a colisões.

Corpos (CorpoRigido.tipo): dinâmico (cai e é empurrado), cinemático (só anda pela velocidade) e
estático (não se mexe; Colisor sem CorpoRigido também é estático).
Para nada atravessar o chão quando anda rápido, o passo é dividido em subpassos de no máximo
``passo_max`` pixels de deslocamento.

Fase ampla (broad phase): grade espacial uniforme (spatial hash). Cada colisor
é inserido nas células que sua AABB toca; só pares que dividem célula são
testados, o que reduz o custo de O(n²) para ~O(n) quando os objetos estão
espalhados.
Fase estreita: círculo×círculo, caixa×caixa e círculo×caixa, devolvendo o
vetor mínimo de separação (MTV).
Obstáculos parados: um colisor sem corpo (ou com corpo estático) que ficou parado por alguns passos vai
para uma grade guardada, calculada uma vez só; pares entre dois parados não são testados. Se ele voltar
a se mexer (a chave da pose mudou), sai da grade guardada e volta a ser lido a cada passo.
Resposta: colisores sólidos com CorpoRigido são afastados pelo MTV, divididos
na proporção inversa das massas. Gatilhos só geram eventos.
Eventos: ao_entrar_colisao / ao_sair_colisao em todos os componentes dos dois objetos.
"""
from __future__ import annotations

import math
from collections import defaultdict


class Fisica:
    def __init__(self, tamanho_celula: float = 96.0):
        self.celula = tamanho_celula
        self.colisores: list = []
        self.corpos: list = []
        self._contatos: set[tuple] = set()
        self._ignorar: set[frozenset] = set()
        self.pares_testados = 0
        self.contatos_quadro = 0
        self.gravidade = (0.0, 0.0)      # px/s² (o projeto define; jogos de cima não têm gravidade)
        self.passo_max = 10.0            # deslocamento máximo por subpasso (px)
        self.max_subpassos = 6
        self._colide: dict = {}          # (camada_a, camada_b) → bool, para não montar frozenset a cada par
        self._parados: dict = {}         # colisor parado → [chave da pose, info, células]
        self._candidatos: dict = {}      # colisor sem corpo que pode ficar parado → [chave, passos parado]
        self._grade_parados: dict = {}
        self._grade_suja = True
        self.passos_para_parar = 20

    # --- registro ---------------------------------------------------------
    def registrar_colisor(self, c):
        self.colisores.append(c)

    def remover_colisor(self, c):
        if c in self.colisores:
            self.colisores.remove(c)
        if self._parados.pop(c, None) is not None:
            self._grade_suja = True
        self._candidatos.pop(c, None)
        # avisa "saiu" para quem estava encostando
        for par in [p for p in self._contatos if c in p]:
            self._contatos.discard(par)
            a, b = par
            if a.gameobject and b.gameobject and not a.gameobject.destruido and not b.gameobject.destruido:
                _avisar(a, b, "ao_sair_colisao")
                _avisar(b, a, "ao_sair_colisao")

    def registrar_corpo(self, c):
        self.corpos.append(c)

    def remover_corpo(self, c):
        if c in self.corpos:
            self.corpos.remove(c)

    def ignorar(self, camada_a: str, camada_b: str) -> None:
        """Camadas que nunca colidem entre si (matriz de colisão)."""
        self._ignorar.add(frozenset((camada_a, camada_b)))
        self._colide.clear()

    def colidem(self, a: str, b: str) -> bool:
        r = self._colide.get((a, b))
        if r is None:
            r = self._colide[(a, b)] = frozenset((a, b)) not in self._ignorar
        return r

    # --- consultas ------------------------------------------------------------
    def consultar_circulo(self, x, y, raio, camada: str | None = None) -> list:
        saida = []
        for c in self.colisores:
            if (camada and c.camada_fisica != camada) or not c.habilitado or \
                    not c.gameobject.ativo_na_hierarquia:
                continue
            cx, cy = c.centro()
            r = c.raio * c.escala() if c.forma == "circulo" else max(c.largura, c.altura) * c.escala() / 2
            if (cx - x) ** 2 + (cy - y) ** 2 <= (raio + r) ** 2:
                saida.append(c)
        return saida

    def mais_proximo(self, x, y, camada: str, raio_max: float = math.inf):
        melhor, dmin = None, raio_max * raio_max
        for c in self.colisores:
            if c.camada_fisica != camada or not c.habilitado or not c.gameobject.ativo_na_hierarquia:
                continue
            cx, cy = c.centro()
            d = (cx - x) ** 2 + (cy - y) ** 2
            if d < dmin:
                melhor, dmin = c, d
        return melhor

    def lancar_raio(self, x, y, dx, dy, distancia, camada: str | None = None, ignorar=None, gatilhos=False):
        """Raio (raycast) de (x, y) na direção (dx, dy) até ``distancia``. Devolve
        (colisor, distância, ponto) do primeiro colisor atingido, ou None.
        ``camada``: só colisores dessa camada física; ``ignorar``: um GameObject (ex.: quem lança)."""
        n = math.hypot(dx, dy) or 1.0
        dx, dy = dx / n, dy / n
        melhor = None
        for c in self.colisores:
            go = c.gameobject
            if go is ignorar or not c.habilitado or not go.ativo_na_hierarquia or (c.gatilho and not gatilhos):
                continue
            if camada and c.camada_fisica != camada:
                continue
            t = _raio_colisor(c, x, y, dx, dy, distancia)
            if t is not None and (melhor is None or t < melhor[1]):
                melhor = (c, t, (x + dx * t, y + dy * t))
        return melhor

    # --- passo da simulação ----------------------------------------------------
    def passo(self, dt: float) -> None:
        corpos = [rb for rb in self.corpos if rb.habilitado and rb.gameobject.ativo_na_hierarquia]
        gx, gy = self.gravidade
        for rb in corpos:
            if rb.tipo == "dinamico":
                rb.vx += gx * rb.escala_gravidade * dt
                rb.vy += gy * rb.escala_gravidade * dt
            if rb.arrasto:
                f = max(0.0, 1.0 - rb.arrasto * dt)
                rb.vx *= f
                rb.vy *= f
            if rb.velocidade_maxima > 0:
                v = math.hypot(rb.vx, rb.vy)
                if v > rb.velocidade_maxima:
                    rb.vx *= rb.velocidade_maxima / v
                    rb.vy *= rb.velocidade_maxima / v
            if rb.congelar_x:
                rb.vx = 0.0
            if rb.congelar_y:
                rb.vy = 0.0
            rb.no_chao = rb.no_teto = False
            rb.na_parede = 0
            rb.contatos = []
        desloc = max((max(abs(rb.vx), abs(rb.vy)) * dt for rb in corpos if rb.tipo != "estatico"), default=0.0)
        n = max(1, min(self.max_subpassos, math.ceil(desloc / self.passo_max)))
        contatos = set()
        for _ in range(n):
            for rb in corpos:
                if rb.tipo != "estatico" and (rb.vx or rb.vy):
                    t = rb.gameobject.transform
                    t.x += rb.vx * dt / n
                    t.y += rb.vy * dt / n
            contatos |= self._detectar_e_resolver()
        self.contatos_quadro = len(contatos)

        novos = contatos - self._contatos
        saidas = self._contatos - contatos
        self._contatos = contatos
        for a, b in novos:
            _avisar(a, b, "ao_entrar_colisao")
            _avisar(b, a, "ao_entrar_colisao")
        for a, b in saidas:
            if not a.gameobject.destruido and not b.gameobject.destruido:
                _avisar(a, b, "ao_sair_colisao")
                _avisar(b, a, "ao_sair_colisao")

    def _ler(self, c):
        """[cx, cy, escala, corpo, meia largura, meia altura] do colisor agora."""
        x, y = c.centro()
        e = c.escala()
        if c.forma == "circulo":
            hw = hh = c.raio * e
        else:
            hw, hh = c.largura * e / 2, c.altura * e / 2
        return [x, y, e, c.gameobject.obter("CorpoRigido"), hw, hh]

    def _celulas(self, i):
        inv = 1.0 / self.celula
        floor = math.floor
        x, y, hw, hh = i[0], i[1], i[4], i[5]
        return [(gx, gy) for gx in range(int(floor((x - hw) * inv)), int(floor((x + hw) * inv)) + 1)
                for gy in range(int(floor((y - hh) * inv)), int(floor((y + hh) * inv)) + 1)]

    def _separar_parados(self, ativos):
        """Divide os colisores em parados (da grade guardada) e móveis (lidos neste passo)."""
        moveis = []
        vivos = set()
        for c in ativos:
            rb = c.gameobject.obter("CorpoRigido")
            if rb is not None and rb.tipo != "estatico":
                moveis.append(c)
                continue
            vivos.add(c)
            chave = c.gameobject.transform.chave_pose() + (c.raio, c.largura, c.altura, c.dx, c.dy, c.forma)
            p = self._parados.get(c)
            if p is not None:
                if p[0] == chave:
                    continue
                del self._parados[c]               # voltou a se mexer
                self._grade_suja = True
                self._candidatos[c] = [chave, 0]
                moveis.append(c)
                continue
            cand = self._candidatos.get(c)
            if cand is None or cand[0] != chave:
                self._candidatos[c] = [chave, 0]
                moveis.append(c)
                continue
            cand[1] += 1
            if cand[1] < self.passos_para_parar:
                moveis.append(c)
                continue
            del self._candidatos[c]                # ficou parado: entra na grade guardada
            info = self._ler(c)
            self._parados[c] = [chave, info, self._celulas(info)]
            self._grade_suja = True
        for c in [c for c in self._parados if c not in vivos]:   # desligados / fora da cena
            del self._parados[c]
            self._grade_suja = True
        if self._grade_suja:
            grade = defaultdict(list)
            for c, (_, _, cels) in self._parados.items():
                for cel in cels:
                    grade[cel].append(c)
            self._grade_parados = grade
            self._grade_suja = False
        return moveis

    def _detectar_e_resolver(self) -> set:
        ativos = [c for c in self.colisores if c.habilitado and c.gameobject.ativo_na_hierarquia]
        moveis = self._separar_parados(ativos)
        parados = self._parados
        grade_parados = self._grade_parados
        # Cada colisor móvel é lido UMA vez por passo: [cx, cy, escala, corpo, meia largura, meia altura],
        # que os testes de par reaproveitam. Quando um par é separado, o centro guardado anda junto.
        info = {}
        grade: dict[tuple, list] = defaultdict(list)
        inv = 1.0 / self.celula
        floor = math.floor
        for c in moveis:
            i = info[c] = self._ler(c)
            x, y, hw, hh = i[0], i[1], i[4], i[5]
            for gx in range(int(floor((x - hw) * inv)), int(floor((x + hw) * inv)) + 1):
                for gy in range(int(floor((y - hh) * inv)), int(floor((y + hh) * inv)) + 1):
                    grade[(gx, gy)].append(c)

        vistos = set()
        contatos = set()
        testados = 0
        colidem = self.colidem

        def testar(a, ia, b, ib):
            nonlocal testados
            if a.gameobject is b.gameobject or not colidem(a.camada_fisica, b.camada_fisica):
                return
            # caixas (AABB) precisam se sobrepor antes do teste exato
            if abs(ia[0] - ib[0]) > ia[4] + ib[4] or abs(ia[1] - ib[1]) > ia[5] + ib[5]:
                return
            par = (a, b) if id(a) < id(b) else (b, a)
            if par in vistos:
                return
            vistos.add(par)
            testados += 1
            mtv = _intersecao(a, b, ia, ib)
            if mtv is None:
                return
            contatos.add(par)
            if not a.gameobject.destruido and not b.gameobject.destruido and not (a.gatilho or b.gatilho):
                _separar(a, b, mtv, ia, ib)

        for cel, lista in grade.items():
            n = len(lista)
            fixos = grade_parados.get(cel, ())
            for i in range(n):
                a = lista[i]
                ia = info[a]
                for k in range(i + 1, n):
                    b = lista[k]
                    testar(a, ia, b, info[b])
                for b in fixos:                    # móvel × parado (parado × parado nunca é testado)
                    testar(a, ia, b, parados[b][1])
        self.pares_testados = testados
        return contatos


def _avisar(c, outro, metodo):
    go = c.gameobject
    if go is None or go.destruido:
        return
    for comp in list(go.componentes):
        if comp.habilitado:
            getattr(comp, metodo)(outro)


def _intersecao(a, b, ia=None, ib=None):
    """Vetor (dx, dy) que, aplicado a ``b``, o separa de ``a``; None se não há contato.
    ``ia``/``ib``: centro e escala já lidos no passo (senão são lidos agora)."""
    ax, ay, ea = ia[:3] if ia else (*a.centro(), a.escala())
    bx, by, eb = ib[:3] if ib else (*b.centro(), b.escala())
    if a.forma == "circulo" and b.forma == "circulo":
        ra, rb = a.raio * ea, b.raio * eb
        dx, dy = bx - ax, by - ay
        d2 = dx * dx + dy * dy
        if d2 >= (ra + rb) ** 2:
            return None
        d = math.sqrt(d2) or 1e-6
        p = ra + rb - d
        return (dx / d * p, dy / d * p) if d > 1e-6 else (p, 0.0)
    if a.forma == "caixa" and b.forma == "caixa":
        hwa, hha = a.largura * ea / 2, a.altura * ea / 2
        hwb, hhb = b.largura * eb / 2, b.altura * eb / 2
        dx, dy = bx - ax, by - ay
        px = hwa + hwb - abs(dx)
        py = hha + hhb - abs(dy)
        if px <= 0 or py <= 0:
            return None
        return (math.copysign(px, dx), 0.0) if px < py else (0.0, math.copysign(py, dy))
    # círculo x caixa
    inverter = a.forma == "circulo"
    caixa, circ = (b, a) if inverter else (a, b)
    (cx, cy, ec), (ox, oy, eo) = ((bx, by, eb), (ax, ay, ea)) if inverter else ((ax, ay, ea), (bx, by, eb))
    hw, hh = caixa.largura * ec / 2, caixa.altura * ec / 2
    r = circ.raio * eo
    qx = min(max(ox, cx - hw), cx + hw)
    qy = min(max(oy, cy - hh), cy + hh)
    dx, dy = ox - qx, oy - qy
    d2 = dx * dx + dy * dy
    if d2 >= r * r:
        return None
    if d2 > 1e-12:
        d = math.sqrt(d2)
        mtv = (dx / d * (r - d), dy / d * (r - d))
    else:  # centro do círculo dentro da caixa: sai pelo lado mais próximo
        ex = hw - abs(ox - cx) + r
        ey = hh - abs(oy - cy) + r
        mtv = (math.copysign(ex, ox - cx), 0.0) if ex < ey else (0.0, math.copysign(ey, oy - cy))
    # mtv empurra o círculo para fora da caixa; convertemos para "empurrar b"
    return (-mtv[0], -mtv[1]) if inverter else mtv


def _corpo(c):
    return c.gameobject.obter("CorpoRigido")


def _so_por_cima(plataforma, corpo_col, rb, nx, ny, prof):
    """Plataforma que só segura quem vem de cima (dá para subir pulando por baixo dela)."""
    if rb is None:
        return False
    return ny > 0.5 and rb.vy <= 1.0 and prof <= max(12.0, abs(rb.vy) / 30.0)


def _separar(a, b, mtv, ia=None, ib=None):
    ra, rb = (ia[3], ib[3]) if ia else (_corpo(a), _corpo(b))
    ma = 0.0 if ra is None or ra.tipo != "dinamico" else 1.0 / max(ra.massa, 1e-6)
    mb = 0.0 if rb is None or rb.tipo != "dinamico" else 1.0 / max(rb.massa, 1e-6)
    soma = ma + mb
    if soma == 0:
        return
    dx, dy = mtv
    prof = math.hypot(dx, dy)
    if prof < 1e-9:
        return
    nx, ny = dx / prof, dy / prof           # normal que empurra b para longe de a
    if getattr(a, "so_por_cima", False) and not _so_por_cima(a, b, rb, nx, ny, prof):
        return
    if getattr(b, "so_por_cima", False) and not _so_por_cima(b, a, ra, -nx, -ny, prof):
        return
    ta, tb = a.gameobject.transform, b.gameobject.transform
    ka, kb = ma / soma, mb / soma
    ta.x -= dx * ka
    ta.y -= dy * ka
    tb.x += dx * kb
    tb.y += dy * kb
    if ia:                                   # o centro guardado acompanha o empurrão
        ia[0] -= dx * ka
        ia[1] -= dy * ka
        ib[0] += dx * kb
        ib[1] += dy * kb
    _responder(rb, b, a, nx, ny, mb > 0)
    _responder(ra, a, b, -nx, -ny, ma > 0)


def _responder(rb, colisor, outro, nx, ny, movel):
    """Corta a velocidade que vai contra a superfície (com quique) e anota chão/teto/parede."""
    if rb is None:
        return
    rb.contatos.append((outro, nx, ny))
    if ny > 0.7:
        rb.no_chao = True
    elif ny < -0.7:
        rb.no_teto = True
    elif abs(nx) > 0.7:
        rb.na_parede = -1 if nx > 0 else 1
    if not movel:
        return
    ro = _corpo(outro)
    ovx, ovy = (ro.vx, ro.vy) if ro is not None and ro.tipo != "estatico" else (0.0, 0.0)
    rvx, rvy = rb.vx - ovx, rb.vy - ovy      # velocidade relativa (plataformas que andam)
    vn = rvx * nx + rvy * ny
    if vn < 0:
        e = rb.elasticidade if abs(vn) > 40 else 0.0
        rb.vx -= (1 + e) * vn * nx
        rb.vy -= (1 + e) * vn * ny


def _raio_colisor(c, x, y, dx, dy, dist):
    cx, cy = c.centro()
    e = c.escala()
    if c.forma == "circulo":
        r = c.raio * e
        fx, fy = x - cx, y - cy
        b = fx * dx + fy * dy
        k = fx * fx + fy * fy - r * r
        disc = b * b - k
        if disc < 0:
            return None
        t = -b - math.sqrt(disc)
        if t < 0:
            t = 0.0 if k <= 0 else None
        return t if t is not None and t <= dist else None
    hw, hh = c.largura * e / 2, c.altura * e / 2
    tmin, tmax = 0.0, dist
    for o, d, lo, hi in ((x, dx, cx - hw, cx + hw), (y, dy, cy - hh, cy + hh)):
        if abs(d) < 1e-9:
            if o < lo or o > hi:
                return None
        else:
            t1, t2 = (lo - o) / d, (hi - o) / d
            if t1 > t2:
                t1, t2 = t2, t1
            tmin, tmax = max(tmin, t1), min(tmax, t2)
            if tmin > tmax:
                return None
    return tmin
