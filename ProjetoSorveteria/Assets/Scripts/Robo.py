"""O corpo dos robôs. Cada comando da DSL é uma ação que LEVA TEMPO: o robô anda até a estação, espera a
vez, trabalha e só então avisa o agente (``Espera.concluir``). Enquanto isso o plano fica parado
(modo com intenções da AgentDSL). Se o comando falha, o agente recebe a falha e procura um ``-!objetivo``.
"""
import math
import random

from agentdsl.interpretador import PENDENTE
from engine2d import Componente, SpriteRenderer
from engine2d.projeto import acao_dsl
from Cardapio import COBERTURAS, ICONES, SABORES, atomo, confere, icone_item, novo_item, texto

# comando: (estação, segundos de trabalho)
COMANDOS = {
    "pegar_casquinha": ("armazem", 0.6), "jogar_fora": ("armazem", 0.4),
    "adicionar_sorvete": ("maquina", 1.1), "limpar": ("maquina", 1.6),
    "adicionar_cobertura": ("coberturas", 1.2),
    "perguntar_pedido": ("balcao", 0.5), "entregar": ("balcao", 0.5), "entregar_para": ("balcao", 0.5),
    "deixar_na_bancada": ("bancada", 0.3), "pegar_da_bancada": ("bancada", 0.3),
    "dancar": (None, 0.8), "esperar": (None, 0.0),
}
FRASES = {"quebrou": "a casquinha quebrou!", "escorregou": "a cobertura escorregou!",
          "maquina_entupida": "a máquina entupiu!", "pedido_errado": "não foi isso que pediram!",
          "cliente_foi_embora": "o cliente foi embora", "maos_cheias": "mãos cheias",
          "sem_casquinha": "sem casquinha na mão", "sem_sorvete": "falta o sorvete",
          "sem_pedido": "não sabe o pedido", "estragado": "o sorvete estragou", "maos_vazias": "mãos vazias",
          "ja_tem_sorvete": "já tem sorvete", "ja_tem_cobertura": "já tem cobertura",
          "sabor_em_falta": "esse sabor não tem nesta fase", "cobertura_em_falta": "essa cobertura não tem aqui",
          "sabor_desconhecido": "sabor desconhecido", "cobertura_desconhecida": "cobertura desconhecida"}


class Robo(Componente):
    CAMPOS = {"velocidade": "float"}
    velocidade = 175.0

    def iniciar(self):
        self.comp = self.obter("ComportamentoAgente")
        self.render = self.obter("SpriteRenderer")
        self.item = None          # o sorvete na mão (dict de Cardapio.novo_item)
        self.pedido = None        # cliente cujo pedido o robô sabe (e ainda não está num sorvete)
        self.anotou = None        # (senha, sabor, cobertura) da última comanda (fases com atendente)
        self.atual = None         # comando em andamento
        self.t = 0.0
        self.falha = ("", 0.0)    # (frase, tempo na tela)
        self.esperando = ""
        self.vendas = 0
        k = int("".join(c for c in self.gameobject.nome if c.isdigit()) or 1)
        self.desvio = ((k - 1) % 3 - 1) * 24
        self.icone = self.cena.criar("item na mão", 5, 6, pai=self.gameobject, escala=0.55,
                                     componentes=[SpriteRenderer(imagem=ICONES["casquinha"], camada=7, visivel=False)])
        self.icone_cob = self.cena.criar("cobertura na mão", 9, 10, pai=self.gameobject, escala=0.32,
                                         componentes=[SpriteRenderer(imagem=ICONES["cereja"], camada=8,
                                                                     visivel=False)])

    @property
    def loja(self):
        return self.cena.servicos["loja"]

    @property
    def ocupado(self):
        ag = getattr(self.comp, "ag", None) if self.comp is not None else None
        return self.atual is not None or bool(ag and ag.intencoes)

    def pedido_atual(self):
        """O cliente cujo pedido o robô está fazendo (o do sorvete na mão ou o que ele anotou)."""
        cli = (self.item or {}).get("pedido") or self.pedido
        return cli if cli is not None and cli.na_loja else None

    # --- começar / terminar comandos ---------------------------------------------------------------
    def comecar(self, nome, args, espera):
        if self.atual is not None:                      # não deveria acontecer: uma intenção por vez
            self._terminar(False, "interrompido")
        est_nome, dur = COMANDOS[nome]
        if nome == "esperar":
            dur = max(0.0, float(args[0]))
        # sem nada para jogar fora / já sabendo um pedido: não precisa nem andar
        if (nome == "jogar_fora" and self.item is None) or (nome == "perguntar_pedido" and self.pedido_atual()):
            if espera is not None:
                espera.concluir(True)
            return
        est = self.loja.estacao(est_nome) if est_nome else None
        self.atual = {"nome": nome, "args": args, "t": dur, "total": dur, "est": est,
                      "fase": "andar" if est is not None else "fazer", "comecou": False, "espera": espera}
        if est_nome and est is None:
            self._terminar(False, f"nao_tem_{est_nome}")

    def _terminar(self, ok, motivo=None):
        a, self.atual = self.atual, None
        self.esperando = ""
        if a is None:
            return
        est = a["est"]
        if est is not None and est.ocupante is self:
            est.ocupante, est.progresso = None, 0.0
        self.transform.rotacao = 0
        if not ok:
            self.falha = (FRASES.get(motivo, motivo or "falhou"), 1.8)
            self.loja.falhou(self, motivo)
        if a["espera"] is not None:
            a["espera"].concluir(ok, motivo)

    def reiniciar(self):
        """Executar/Parar: larga o comando, joga fora o que tem na mão e esquece o pedido
        (o cliente volta a esperar alguém perguntar)."""
        a, self.atual = self.atual, None
        if a is not None:
            if a["espera"] is not None:
                a["espera"].cancelar()
            if a["est"] is not None and a["est"].ocupante is self:
                a["est"].ocupante, a["est"].progresso = None, 0.0
        for cli in ((self.item or {}).get("pedido"), self.pedido):
            if cli is not None and cli.na_loja:
                cli.anotado_por = None
        self.item, self.pedido, self.anotou = None, None, None
        self.esperando = ""
        self.transform.rotacao = 0

    # --- quadro --------------------------------------------------------------------------------------
    def atualizar(self, dt):
        self.t += dt
        self.falha = (self.falha[0], max(0.0, self.falha[1] - dt))
        if self.atual is not None:
            self._avancar(dt)
        self.icone.obter("SpriteRenderer").visivel = self.item is not None
        cob = self.icone_cob.obter("SpriteRenderer")
        cob.visivel = bool(self.item and self.item["cobertura"] and not self.item["estragado"])
        if self.item is not None:
            self.icone.obter("SpriteRenderer").trocar_imagem(icone_item(self.item))
            if cob.visivel:
                cob.trocar_imagem(ICONES[self.item["cobertura"]])
        if self.comp is not None and getattr(self.comp, "ag", None) is not None:
            self.comp.perceber(self.percepcoes())

    def _andar(self, dt, est):
        tx, ty = est.ponto(self.desvio)
        x, y = self.transform.x, self.transform.y
        dx, dy = tx - x, ty - y
        d = math.hypot(dx, dy)
        passo = self.velocidade * dt
        if d <= passo:
            self.transform.x, self.transform.y = tx, ty
            self.transform.rotacao = 0
            return True
        self.transform.x += dx / d * passo
        self.transform.y += dy / d * passo
        if abs(dx) > 1 and self.render is not None:
            self.render.virar_x = dx < 0
        self.transform.rotacao = math.sin(self.t * 18) * 4
        return False

    def _avancar(self, dt):
        a = self.atual
        nome, args, est = a["nome"], a["args"], a["est"]
        if a["fase"] == "andar":
            if not self._andar(dt, est):
                return
            a["fase"] = "fila"
        if a["fase"] == "fila":
            if est.ocupante is not None and est.ocupante is not self:
                self.esperando = "esperando a vez"
                return
            est.ocupante = self
            a["fase"] = "fazer"
        if not a["comecou"]:
            motivo = self._checar(nome, args)
            if motivo:
                return self._terminar(False, motivo)
            r = self._preparar(nome, est)
            if r == "esperar":
                return
            self.esperando = ""
            a["comecou"] = True
        a["t"] -= dt
        if est is not None and a["total"] > 0:
            est.progresso = min(1.0, 1 - a["t"] / a["total"])
        if nome == "dancar":
            self.transform.rotacao = (1 - max(0.0, a["t"]) / a["total"]) * 360
        if a["t"] > 0:
            return
        motivo = self._executar(nome, args, est)
        self._terminar(motivo is None, motivo)

    # --- regras dos comandos ---------------------------------------------------------------------------
    def _checar(self, nome, args):
        """Dá para fazer o comando? Devolve o motivo da falha ou None (conferido ao chegar na estação)."""
        item, fase = self.item, self.loja.fase
        a = args[0] if args else None
        if nome == "pegar_casquinha":
            return "maos_cheias" if item else None
        if nome in ("adicionar_sorvete", "adicionar_cobertura", "entregar", "entregar_para"):
            if not item:
                return "sem_casquinha"
            if item["estragado"]:
                return "estragado"
            if nome == "adicionar_sorvete":
                if item["sabor"]:
                    return "ja_tem_sorvete"
                if a not in SABORES:
                    return "sabor_desconhecido"
                if a not in fase["sabores"]:
                    return "sabor_em_falta"
                return "maquina_entupida" if self.loja.estacao("maquina").entupida else None
            if not item["sabor"]:
                return "sem_sorvete"
            if nome == "adicionar_cobertura":
                if item["cobertura"]:
                    return "ja_tem_cobertura"
                if a not in COBERTURAS:
                    return "cobertura_desconhecida"
                return "cobertura_em_falta" if a not in fase["coberturas"] else None
            if nome == "entregar" and item["pedido"] is None and self.pedido is None:
                return "sem_pedido"
        if nome == "deixar_na_bancada" and not item:
            return "maos_vazias"
        if nome == "pegar_da_bancada" and item:
            return "maos_cheias"
        return None

    def _preparar(self, nome, est):
        """Antes de começar a contar o tempo. "esperar" = ainda não dá (tenta no próximo quadro)."""
        if nome == "perguntar_pedido":
            cli = self.loja.anotar(self)
            if cli is None:
                # sem cliente: libera o balcão para quem precisa entregar e tenta de novo
                self.esperando = "esperando cliente"
                est.ocupante, est.progresso = None, 0.0
                self.atual["fase"] = "fila"
                return "esperar"
            if self.loja.fase["comandas"]:
                # comanda: o robô só anota (senha, sabor, cobertura); quem fizer entrega pela senha
                cli.senha = self.loja.nova_senha()
                self.anotou = (cli.senha, cli.pedido["sabor"], cli.pedido["cobertura"] or "nada")
            elif self.item is not None and self.item["pedido"] is None:
                self.item["pedido"] = cli
            else:
                self.pedido = cli
        elif (nome == "deixar_na_bancada" and est.item is not None) or (nome == "pegar_da_bancada"
                                                                       and est.item is None):
            # espera sem segurar a bancada: quem vai deixar/pegar o sorvete precisa poder chegar nela
            self.esperando = "bancada ocupada" if nome == "deixar_na_bancada" else "bancada vazia"
            est.ocupante, est.progresso = None, 0.0
            self.atual["fase"] = "fila"
            return "esperar"
        return None

    def _azar(self, nome):
        return random.random() < self.loja.fase["falhas"].get(nome, 0.0)

    def _executar(self, nome, args, est):
        """Faz o comando (no fim do tempo). Devolve None se deu certo ou o motivo da falha."""
        loja = self.loja
        a = args[0] if args else None
        if nome == "pegar_casquinha":
            if self._azar(nome):
                loja.efeito(self, "quebrou!")
                return "quebrou"
            self.item, self.pedido = novo_item(self.pedido), None
        elif nome == "jogar_fora":
            cli = self.item["pedido"] if self.item else None
            if cli is not None and cli.na_loja and self.pedido is None:
                self.pedido = cli                       # o pedido continua valendo
            self.item = None
        elif nome == "adicionar_sorvete":
            est.usos += 1
            limite = loja.fase["maquina_entope"]
            if limite and est.usos > limite:
                est.entupida = True
                self.item["estragado"] = True
                if not loja.fase["maquina_trava"]:
                    loja.entupiu()
                return "maquina_entupida"
            self.item["sabor"] = a
        elif nome == "limpar":
            est.usos, est.entupida = 0, False
            loja.efeito(self, "limpinha!", (150, 220, 255))
        elif nome == "adicionar_cobertura":
            if self._azar(nome):
                self.item["estragado"] = True
                loja.efeito(self, "escorregou!")
                return "escorregou"
            self.item["cobertura"] = a
        elif nome == "entregar":
            cli = self.item["pedido"] or self.pedido
            if self.item["pedido"] is None:
                self.pedido = None
            item, self.item = self.item, None
            if cli is None or not cli.na_loja:
                return "cliente_foi_embora"
            if not loja.entregar(self, item, cli):
                return "pedido_errado"
            self.vendas += 1
        elif nome == "entregar_para":
            item, self.item = self.item, None
            cli = loja.cliente_com_senha(int(a))
            if cli is None:
                return "cliente_foi_embora"
            if not loja.entregar(self, item, cli):
                return "pedido_errado"
            self.vendas += 1
        elif nome == "deixar_na_bancada":
            est.item, self.item = self.item, None
        elif nome == "pegar_da_bancada":
            self.item, est.item = est.item, None
        return None

    # --- o que o robô percebe ------------------------------------------------------------------------
    def percepcoes(self):
        loja, item = self.loja, self.item
        p = {("fila", (loja.fila_sem_pedido(),))}
        if item is None:
            p.add(("livre", ()))
        else:
            p.add(("segurando", ()))
            if item["estragado"]:
                p.add(("estragado", ()))
            if item["sabor"]:
                p.add(("tem_sorvete", (atomo(item["sabor"]),)))
            if item["cobertura"]:
                p.add(("tem_cobertura", (atomo(item["cobertura"]),)))
        cli = self.pedido_atual()
        if cli is not None:
            p.add(("tem_pedido", ()))
            p.add(("pedido_sabor", (atomo(cli.pedido["sabor"]),)))
            if cli.pedido["cobertura"]:
                p.add(("pedido_cobertura", (atomo(cli.pedido["cobertura"]),)))
        if self.anotou is not None:
            n, s, c = self.anotou
            p.add(("anotou", (n, atomo(s), atomo(c))))
        if loja.fase["comandas"]:
            for c in loja.clientes:
                if c.senha is not None and c.estado == "esperando":
                    p.add(("esperando", (c.senha,)))
        banc = loja.estacao("bancada")
        if banc is not None and banc.item is not None:
            p.add(("bancada_cheia", ()))
        return p

    def descricao(self):
        if self.atual is None:
            return "trabalhando" if self.ocupado else "parado"
        a = self.atual
        base = a["nome"] + (f"({', '.join(texto(x) for x in a['args'])})" if a["args"] else "")
        return base + (f" ({self.esperando})" if self.esperando else "")

    def desenhar_ui(self, ui):
        x, y = ui.mundo_para_tela(self.transform.x, self.transform.y)
        ui.texto(x, y + 38, self.gameobject.nome, 12, ancora="center", negrito=True, cor=(255, 250, 235))
        if self.pedido_atual() is not None:
            ui.retangulo((x - 30, y - 30, 11, 14), (255, 255, 255), borda=(90, 90, 90), raio=2)
        if self.falha[1] > 0:
            ui.texto(x, y - 50, "X  " + self.falha[0], 13, ancora="center", negrito=True, cor=(255, 95, 85))
        elif self.esperando:
            ui.texto(x, y - 46, "...", 18, ancora="center", negrito=True)


def _robo(corpo):
    if corpo is None or corpo.gameobject is None or corpo.gameobject.destruido:
        return None
    return corpo.obter("Robo")


def _registrar(nome, *tipos, descricao=""):
    def acao(corpo, agente, *args):
        r = _robo(corpo)
        if r is None:
            return False
        espera = agente.esperar_acao()
        r.comecar(nome, [a if isinstance(a, (int, float)) else texto(a) for a in args], espera)
        return PENDENTE
    acao_dsl(nome, *tipos, descricao=descricao)(acao)


_registrar("perguntar_pedido", descricao="vai ao balcão e anota o pedido do próximo cliente")
_registrar("pegar_casquinha", descricao="pega uma casquinha no armazém")
_registrar("adicionar_sorvete", "atomo", descricao="máquina: creme, chocolate ou misto")
_registrar("adicionar_cobertura", "atomo", descricao="coberturas: granulado ou cereja")
_registrar("entregar", descricao="entrega o sorvete a quem pediu")
_registrar("entregar_para", "num", descricao="entrega o sorvete na mão ao cliente da senha N")
_registrar("jogar_fora", descricao="joga fora o que está na mão (o pedido continua valendo)")
_registrar("limpar", descricao="limpa a máquina de sorvete")
_registrar("deixar_na_bancada", descricao="deixa o sorvete na bancada")
_registrar("pegar_da_bancada", descricao="pega o sorvete da bancada")
_registrar("dancar", descricao="dá uma voltinha")
_registrar("esperar", "num", descricao="fica parado alguns segundos")
