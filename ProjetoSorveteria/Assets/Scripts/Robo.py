"""O corpo dos robôs. Cada comando da DSL é uma ação que LEVA TEMPO: o robô anda até a estação, espera a
vez, trabalha e só então avisa o agente (``Espera.concluir``). Enquanto isso o plano fica parado
(modo com intenções da AgentDSL). Se o comando falha, o agente recebe a falha e procura um ``-!objetivo``.

Nas fases com cargos, cada robô só trabalha nas estações do cargo dele: o sorvete passa de um para outro
pelas bancadas e o que cada um sabe (o pedido, uma falha) precisa ser CONTADO aos outros.
"""
import math
import random

from agentdsl.interpretador import PENDENTE
from engine2d import Componente, SpriteRenderer
from engine2d.projeto import acao_dsl
from Cardapio import (BANCADAS, CALDAS, COBERTURAS, ICONES, SABORES, atomo, icone_item, novo_item, ou_nada,
                      texto)

# comando: (estação, segundos de trabalho). "bancada" = a bancada do argumento (deixar/pegar).
COMANDOS = {
    "perguntar_pedido": ("balcao", 0.5), "perguntar": ("balcao", 0.5),
    "pegar_casquinha": ("armazem", 0.6),
    "adicionar_sorvete": ("maquina", 1.0), "limpar": ("maquina", 1.5),
    "adicionar_calda": ("caldas", 0.9), "repor_calda": ("caldas", 1.6),
    "adicionar_cobertura": ("coberturas", 1.0),
    "entregar": ("balcao", 0.4), "entregar_para": ("balcao", 0.4),
    "deixar": ("bancada", 0.3), "pegar": ("bancada", 0.3),
    "jogar_fora": (None, 0.3), "dancar": (None, 0.8), "esperar": (None, 0.0),
}
FRASES = {"quebrou": "a casquinha quebrou!", "escorregou": "a cobertura escorregou!",
          "maquina_entupida": "a máquina entupiu!", "calda_acabou": "a calda acabou!",
          "pedido_errado": "não foi isso que pediram!", "cliente_foi_embora": "o cliente foi embora",
          "cliente_nao_esta": "esse cliente não está na fila", "maos_cheias": "mãos cheias",
          "sem_casquinha": "sem casquinha na mão", "sem_sorvete": "falta o sorvete",
          "sem_pedido": "não sabe o pedido", "estragado": "o sorvete estragou", "maos_vazias": "mãos vazias",
          "ja_tem_sorvete": "já tem sorvete", "ja_tem_calda": "já tem calda", "ja_tem_cobertura": "já tem cobertura",
          "calda_depois_da_cobertura": "a calda vai antes da cobertura",
          "sabor_em_falta": "esse sabor não tem nesta fase", "calda_em_falta": "essa calda não tem aqui",
          "cobertura_em_falta": "essa cobertura não tem aqui", "sabor_desconhecido": "sabor desconhecido",
          "calda_desconhecida": "calda desconhecida", "cobertura_desconhecida": "cobertura desconhecida",
          "bancada_desconhecida": "essa bancada não existe", "fora_do_cargo": "não é do meu cargo"}


class Robo(Componente):
    CAMPOS = {"velocidade": "float"}
    velocidade = 175.0

    def iniciar(self):
        self.comp = self.obter("ComportamentoAgente")
        self.render = self.obter("SpriteRenderer")
        self.item = None          # o sorvete na mão (dict de Cardapio.novo_item)
        self.pedido = None        # cliente cujo pedido o robô sabe (e ainda não está num sorvete)
        self.anotados = {}        # número -> cliente: os pedidos que ESTE robô perguntou
        self.atual = None         # comando em andamento
        self.t = 0.0
        self.t_trabalho = 0.0     # tempo andando ou trabalhando (sem contar as esperas)
        self.falha = ("", 0.0)    # (frase, tempo na tela)
        self.esperando = ""
        self.vendas = 0
        k = int("".join(c for c in self.gameobject.nome if c.isdigit()) or 1)
        self.desvio = ((k - 1) % 3 - 1) * 22
        self.icone = self.cena.criar("item na mão", 5, 6, pai=self.gameobject, escala=0.55,
                                     componentes=[SpriteRenderer(imagem=ICONES["casquinha"], camada=7, visivel=False)])
        self.icone_calda = self.cena.criar("calda na mão", 5, 10, pai=self.gameobject, escala=0.4,
                                           componentes=[SpriteRenderer(imagem=ICONES["morango"], camada=8,
                                                                       visivel=False)])
        self.icone_cob = self.cena.criar("cobertura na mão", 9, 12, pai=self.gameobject, escala=0.32,
                                         componentes=[SpriteRenderer(imagem=ICONES["cereja"], camada=9,
                                                                     visivel=False)])

    @property
    def loja(self):
        return self.cena.servicos["loja"]

    @property
    def nome(self):
        return self.gameobject.nome

    @property
    def cargo(self):
        """(nome do cargo, estações) ou None quando o robô pode usar tudo."""
        return self.loja.fase.get("cargos", {}).get(self.nome)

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
        if est_nome == "bancada":
            est_nome = args[0] if args else ""
        # sem nada para jogar fora / já sabendo um pedido: não precisa nem andar
        if (nome == "jogar_fora" and self.item is None) or (nome == "perguntar_pedido" and self.pedido_atual()):
            if espera is not None:
                espera.concluir(True)
            return
        est = self.loja.estacao(est_nome) if est_nome else None
        if espera is not None:                          # desistir / enquanto: para a ação na hora
            espera.ao_cancelar = lambda: self._cancelar(espera)
        self.atual = {"nome": nome, "args": args, "t": dur, "total": dur, "est": est,
                      "fase": "andar" if est is not None else "fazer", "comecou": False, "espera": espera}
        if nome in ("deixar", "pegar") and est_nome not in BANCADAS:
            self._terminar(False, "bancada_desconhecida")
        elif est_nome and self.cargo is not None and est_nome not in self.cargo[1]:
            self._terminar(False, "fora_do_cargo")
        elif est_nome and est is None:
            self._terminar(False, f"nao_tem_{est_nome}")

    def _cancelar(self, espera):
        """O agente largou a intenção: o robô para o que estava fazendo (sem contar como falha)."""
        a = self.atual
        if a is None or a["espera"] is not espera:
            return
        self.atual, self.esperando = None, ""
        est = a["est"]
        if est is not None and est.ocupante is self:
            est.ocupante, est.progresso = None, 0.0
        self.transform.rotacao = 0
        self.falha = ("desisti!", 1.2)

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
        """Executar/Parar: larga o comando, joga fora o que tem na mão e esquece os pedidos."""
        a, self.atual = self.atual, None
        if a is not None:
            if a["espera"] is not None:
                a["espera"].cancelar()
            if a["est"] is not None and a["est"].ocupante is self:
                a["est"].ocupante, a["est"].progresso = None, 0.0
        self.item, self.pedido = None, None
        self.anotados = {}
        self.esperando = ""
        self.transform.rotacao = 0

    # --- quadro --------------------------------------------------------------------------------------
    def atualizar(self, dt):
        self.t += dt
        self.falha = (self.falha[0], max(0.0, self.falha[1] - dt))
        if self.atual is not None:
            if not self.esperando and self.atual["nome"] != "esperar":
                self.t_trabalho += dt
            self._avancar(dt)
        it = self.item
        bom = bool(it and not it["estragado"])
        self.icone.obter("SpriteRenderer").visivel = it is not None
        cal = self.icone_calda.obter("SpriteRenderer")
        cal.visivel = bom and bool(it["calda"])
        cob = self.icone_cob.obter("SpriteRenderer")
        cob.visivel = bom and bool(it["cobertura"])
        if it is not None:
            self.icone.obter("SpriteRenderer").trocar_imagem(icone_item(it))
            if cal.visivel:
                cal.trocar_imagem(ICONES[it["calda"]])
            if cob.visivel:
                cob.trocar_imagem(ICONES[it["cobertura"]])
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

    def _liberar(self, est, motivo):
        """Espera sem segurar a estação (quem precisa dela consegue usar) e tenta de novo no próximo quadro."""
        self.esperando = motivo
        est.ocupante, est.progresso = None, 0.0
        self.atual["fase"] = "fila"
        return "esperar"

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
            r = self._preparar(nome, args, est)
            if r == "esperar":
                return
            if r:
                return self._terminar(False, r)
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
        if nome in ("adicionar_sorvete", "adicionar_calda", "adicionar_cobertura", "entregar", "entregar_para"):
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
            if nome == "adicionar_calda":
                if item["calda"]:
                    return "ja_tem_calda"
                if item["cobertura"]:
                    return "calda_depois_da_cobertura"
                if a not in CALDAS:
                    return "calda_desconhecida"
                return "calda_em_falta" if a not in fase["caldas"] else None
            if nome == "adicionar_cobertura":
                if item["cobertura"]:
                    return "ja_tem_cobertura"
                if a not in COBERTURAS:
                    return "cobertura_desconhecida"
                return "cobertura_em_falta" if a not in fase["coberturas"] else None
            if nome == "entregar" and item["pedido"] is None and self.pedido is None:
                return "sem_pedido"
        if nome == "deixar" and not item:
            return "maos_vazias"
        if nome == "pegar" and item:
            return "maos_cheias"
        return None

    def _preparar(self, nome, args, est):
        """Antes de começar a contar o tempo. "esperar" = ainda não dá; outro texto = falhou."""
        loja = self.loja
        if nome in ("perguntar_pedido", "perguntar"):
            if nome == "perguntar":
                cli = loja.cliente_numero(int(args[0]))
                if cli is None:
                    return "cliente_nao_esta"
                if cli.estado != "esperando":
                    return self._liberar(est, "o cliente está chegando")
            else:
                # sem número: o primeiro cliente da fila que ESTE robô ainda não perguntou
                cli = next((c for c in loja.clientes if c.estado == "esperando" and c.numero not in self.anotados),
                           None)
                if cli is None:
                    return self._liberar(est, "esperando cliente")
            self.atual["cliente"] = cli
        elif nome == "deixar" and est.item is not None:
            return self._liberar(est, "bancada ocupada")
        elif nome == "pegar" and est.item is None:
            return self._liberar(est, "bancada vazia")
        return None

    def _azar(self, nome):
        return random.random() < self.loja.fase["falhas"].get(nome, 0.0)

    def _executar(self, nome, args, est):
        """Faz o comando (no fim do tempo). Devolve None se deu certo ou o motivo da falha."""
        loja = self.loja
        a = args[0] if args else None
        if nome in ("perguntar_pedido", "perguntar"):
            cli = self.atual["cliente"]
            if not cli.na_loja:
                return "cliente_foi_embora"
            loja.perguntar(self, cli)
            self.anotados[cli.numero] = cli
            if self.item is not None and self.item["pedido"] is None:
                self.item["pedido"] = cli
            else:
                self.pedido = cli
        elif nome == "pegar_casquinha":
            if self._azar(nome):
                loja.efeito(self, "quebrou!")
                return "quebrou"
            self.item, self.pedido = novo_item(self.pedido), None
        elif nome == "jogar_fora":
            cli = self.item["pedido"] if self.item else None
            if cli is not None and cli.na_loja and self.pedido is None:
                self.pedido = cli                       # o pedido continua valendo
            self.item = None
            loja.jogados += 1
        elif nome == "adicionar_sorvete":
            est.usos += 1
            limite = loja.fase["maquina_entope"]
            if limite and est.usos > limite:
                est.entupida = True
                self.item["estragado"] = True
                loja.entupiu()
                return "maquina_entupida"
            self.item["sabor"] = a
        elif nome == "limpar":
            est.usos, est.entupida = 0, False
            loja.efeito(self, "limpinha!", (150, 220, 255))
        elif nome == "adicionar_calda":
            if loja.fase["calda_doses"]:
                if est.doses.get(a, 0) <= 0:
                    return "calda_acabou"
                est.doses[a] -= 1
            self.item["calda"] = a
        elif nome == "repor_calda":
            est.encher(loja.fase["calda_doses"])
            loja.efeito(self, "calda cheia!", (150, 220, 255))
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
            cli = loja.cliente_numero(int(a))
            if cli is None:
                return "cliente_foi_embora"
            if not loja.entregar(self, item, cli):
                return "pedido_errado"
            self.vendas += 1
        elif nome == "deixar":
            est.item, self.item = self.item, None
        elif nome == "pegar":
            self.item, est.item = est.item, None
        return None

    # --- o que o robô percebe ------------------------------------------------------------------------
    def percepcoes(self):
        loja, item = self.loja, self.item
        p = {("meu_nome", (atomo(self.nome),))}
        if item is None:
            p.add(("livre", ()))
        else:
            p.add(("segurando", ()))
            if item["estragado"]:
                p.add(("estragado", ()))
            if item["sabor"]:
                p.add(("tem_sorvete", (atomo(item["sabor"]),)))
            if item["calda"]:
                p.add(("tem_calda", (atomo(item["calda"]),)))
            if item["cobertura"]:
                p.add(("tem_cobertura", (atomo(item["cobertura"]),)))
        cli = self.pedido_atual()
        if cli is not None:
            ped = cli.pedido
            p |= {("tem_pedido", ()), ("pedido_numero", (cli.numero,)), ("pedido_sabor", (atomo(ped["sabor"]),)),
                  ("pedido_calda", (ou_nada(ped["calda"]),)), ("pedido_cobertura", (ou_nada(ped["cobertura"]),))}
        for n, c in list(self.anotados.items()):
            if not c.na_loja:
                del self.anotados[n]
                continue
            ped = c.pedido
            p.add(("anotou", (n, atomo(ped["sabor"]), ou_nada(ped["calda"]), ou_nada(ped["cobertura"]))))
        for c in loja.clientes:
            if c.estado == "esperando":
                p.add(("esperando", (c.numero,)))
        return p

    def descricao(self):
        if self.atual is None:
            return "trabalhando" if self.ocupado else "parado"
        a = self.atual
        base = a["nome"] + (f"({', '.join(texto(x) for x in a['args'])})" if a["args"] else "")
        return base + (f" ({self.esperando})" if self.esperando else "")

    def aproveitamento(self):
        t = self.loja.tempo
        return min(1.0, self.t_trabalho / t) if t > 1 else 0.0

    def desenhar_ui(self, ui):
        x, y = ui.mundo_para_tela(self.transform.x, self.transform.y)
        ui.texto(x, y + 38, self.nome, 12, ancora="center", negrito=True, cor=(255, 250, 235))
        if self.cargo is not None:
            ui.texto(x, y + 51, self.cargo[0], 10, ancora="center", cor=(255, 225, 150))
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


_registrar("perguntar_pedido", descricao="pergunta o pedido ao primeiro cliente que ESTE robô ainda não perguntou")
_registrar("perguntar", "num", descricao="pergunta o pedido ao cliente número N")
_registrar("pegar_casquinha", descricao="pega uma casquinha no armazém (pode quebrar)")
_registrar("adicionar_sorvete", "atomo", descricao="máquina: creme, chocolate ou misto (a máquina entope)")
_registrar("adicionar_calda", "atomo", descricao="caldas: morango ou caramelo (a calda acaba)")
_registrar("adicionar_cobertura", "atomo", descricao="coberturas: granulado ou cereja (pode escorregar)")
_registrar("entregar", descricao="entrega o sorvete a quem pediu")
_registrar("entregar_para", "num", descricao="entrega o sorvete ao cliente número N")
_registrar("jogar_fora", descricao="joga fora o que está na mão (o pedido continua valendo)")
_registrar("limpar", descricao="limpa a máquina de sorvete")
_registrar("repor_calda", descricao="enche de novo os potes de calda")
_registrar("deixar", "atomo", descricao="deixa o sorvete na bancada (bancada1, bancada2 ou bancada3)")
_registrar("pegar", "atomo", descricao="pega o sorvete da bancada (bancada1, bancada2 ou bancada3)")
_registrar("dancar", descricao="dá uma voltinha")
_registrar("esperar", "num", descricao="fica parado alguns segundos")
