"""O agente BDI e o seu ciclo de raciocínio.

A cada ciclo o agente:
  1. percebe o ambiente (as percepções viram crenças e geram eventos);
  2. trata TODOS os eventos que estão na fila, do mais antigo ao mais novo:
     para cada um procura os planos aplicáveis (gatilho encaixa e contexto vale),
     escolhe o primeiro e cria uma intenção com ele;
  3. avança as intenções, revezando entre elas (round-robin), até fazer UMA
     ação no ambiente. Passos que só mexem na "cabeça" (+b, -b, !g, contar,
     desistir) não gastam o ciclo; a ação no ambiente gasta, porque o agente
     tem um corpo só (no RoboCup, por exemplo, é um comando por ciclo).

Assim o mesmo agente serve num mundo por turnos (chame Ambiente.rodar) e num
mundo em tempo real (chame agente.ciclo() a cada ciclo do simulador).
"""

from collections import deque

from .crencas import BaseDeCrencas, Crenca, substituir, unificar
from .planos import (ADICIONOU_CRENCA, NOVO_OBJETIVO, OBJETIVO_FALHOU, REMOVEU_CRENCA, Evento,
                     Opcao)

# Proteção contra laço infinito de pensamento (ex.: +!g <- !g.): no máximo
# tantos passos por ciclo; o que sobrar continua no próximo ciclo.
MAXIMO_DE_PASSOS_POR_CICLO = 100


class Quadro:
    """Um plano em andamento: qual plano, com que variáveis e em que passo está."""

    def __init__(self, plano, ligacoes, evento):
        self.plano = plano
        self.ligacoes = ligacoes
        self.evento = evento        # o evento que escolheu este plano (para saber o objetivo)
        self.proximo = 0            # índice do próximo passo do corpo

    def terminou(self):
        return self.proximo >= len(self.plano.corpo)


class Intencao:
    """Uma pilha de planos: embaixo o objetivo principal, em cima o subobjetivo atual."""

    def __init__(self, id):
        self.id = id
        self.quadros = []


class Agente:
    def __init__(self, nome, rastro=False):
        self.nome = nome
        self.crencas = BaseDeCrencas()
        self.planos = []
        self.eventos = deque()      # fila: o primeiro que entra é o primeiro tratado
        self.intencoes = []         # a primeira da lista é a próxima a andar
        self.ambiente = None        # preenchido por Ambiente.adicionar_agente
        self.mostrar_rastro = rastro   # True: imprime cada plano escolhido
        self.regras = []            # regras do .asl (cabeca :- corpo), usadas nas consultas
        self.acoes_usadas = []      # (nome, quantos argumentos, "arquivo:linha") das ações do .asl
        self._ultimo_id = 0
        self._passos_neste_ciclo = 0

    def __repr__(self):
        return (f"<Agente {self.nome}: {len(self.crencas)} crenças, {len(self.planos)} planos, "
                f"{len(self.intencoes)} intenções>")

    # ----- olhar dentro do agente (do seu programa) ----------------------------------
    def listar_crencas(self):
        """Todas as crenças, na ordem em que entraram. Cada uma tem .predicado, .argumentos e .fonte."""
        return self.crencas.todas()

    def listar_objetivos(self):
        """Os objetivos que o agente está perseguindo agora (e os pedidos que ainda vai tratar)."""
        objetivos = []
        for intencao in self.intencoes:
            for quadro in intencao.quadros:
                if quadro.evento.tipo == NOVO_OBJETIVO:
                    objetivos.append(quadro.evento.literal)
        for evento in self.eventos:
            if evento.tipo == NOVO_OBJETIVO:
                objetivos.append(evento.literal)
        return objetivos

    def listar_planos(self):
        """Os planos como texto, na ordem em que são testados."""
        return [plano.texto() for plano in self.planos]

    def valor(self, predicado, posicao=0):
        """O argumento da primeira crença com esse nome: com carteira(500), valor("carteira") -> 500.
        None se o agente não tem essa crença."""
        for crenca in self.crencas.todas():
            if crenca.predicado == predicado and posicao < len(crenca.argumentos):
                return crenca.argumentos[posicao]
        return None

    def consultar(self, pergunta):
        """Pergunta em AgentSpeak; devolve uma lista com as respostas (vazia se não há).
            consultar("estoque(leite, Q)")       -> [{"Q": 20}]
            consultar("sujo(C) & bateria(B)")    -> [{"C": "sala", "B": 30}, {"C": "quarto", "B": 30}]
        Usa as crenças, as regras do .asl e as condições do ambiente, como um contexto."""
        from .asl import consultar
        return consultar(self, pergunta)

    def acredita(self, pergunta):
        """True se a pergunta tem resposta: acredita("sujo(sala)")."""
        return len(self.consultar(pergunta)) > 0

    # ----- mudar o agente pelo seu programa (texto em AgentSpeak ou Crenca) -----------
    def crer(self, crenca):
        """crer("carteira(600)"): acrescenta a crença (gera +carteira(600))."""
        return self.adicionar_crenca(_literal(crenca))

    def esquecer(self, crenca):
        """esquecer("carteira(_)"): tira a primeira que encaixa (gera -carteira(...))."""
        return self.remover_crenca(_literal(crenca))

    def esquecer_todas(self, crenca):
        """esquecer_todas("sujo(_)"): tira todas as que encaixam (.abolish do Jason). Devolve quantas."""
        padrao = _literal(crenca)
        quantas = 0
        while self.remover_crenca(padrao):
            quantas += 1
        return quantas

    def dar_objetivo(self, objetivo):
        """dar_objetivo("limpar(sala)"): o agente passa a querer isso (gera +!limpar(sala))."""
        self.adicionar_objetivo(_literal(objetivo))

    def pedir(self, destino, objetivo):
        """Pede a outro agente que alcance um objetivo (.send(destino, achieve, g) do Jason)."""
        from .asl import enviar_mensagem
        return enviar_mensagem(self, destino, "achieve", _literal(objetivo))

    # ----- montar o agente pelo código (a outra opção, sem arquivo .asl) ------------
    #     robo = bdi.Agente("robo")
    #     robo.crer("bateria_minima(20)")
    #     robo.adicionar_regra("tem_bateria :- bateria(B) & B >= 20.")
    #     robo.adicionar_plano("+!limpar(C) : sujo(C) & tem_bateria <- aspirar(C).")
    #     robo.dar_objetivo("limpar_casa")
    #     robo.salvar_asl("agentes/robo.asl")      # opcional: vira um .asl de verdade
    def adicionar_asl(self, texto):
        """Acrescenta um pedaço de AgentSpeak (crenças, !objetivos, regras e planos, quantos quiser),
        como se estivesse num .asl. Devolve o próprio agente."""
        from .asl import ler_texto
        ler_texto(texto, "<" + self.nome + ">").instalar(self)
        return self

    def adicionar_plano(self, plano):
        """Um plano em AgentSpeak ("+!g : ctx <- corpo.") ou um objeto Plano. Devolve o agente."""
        if isinstance(plano, str):
            self._adicionar_um("plano", plano, "planos")
            return self
        self.planos.append(plano)
        plano.numero = len(self.planos)
        return self

    def remover_plano(self, qual):
        """Tira planos do agente. qual pode ser:
            o número do plano (1 = o primeiro):      remover_plano(2)
            o rótulo (@nome no .asl):                remover_plano("pegar_bola")
            o gatilho (tira todos daquele evento):   remover_plano("+!limpar(C)")
            o plano inteiro, como foi escrito:        remover_plano("+!limpar(C) <- +limpo(C).")
        Espaços não importam. Devolve quantos planos saíram."""
        antes = len(self.planos)
        if isinstance(qual, int):
            if 1 <= qual <= len(self.planos):
                del self.planos[qual - 1]
        else:
            procurado = _sem_espacos(qual).lstrip("@").rstrip(".")
            self.planos = [p for p in self.planos
                           if procurado not in (p.rotulo, _sem_espacos(p.gatilho.texto()),
                                                _sem_espacos(p.texto()).rstrip("."))]
        for numero, plano in enumerate(self.planos, start=1):
            plano.numero = numero
        return antes - len(self.planos)

    def remover_regra(self, qual):
        """Tira regras: pelo nome da cabeça ("rico"), pela cabeça ("pode_pagar(P)") ou pela regra
        inteira ("rico :- saldo(S) & S > 100."). Devolve quantas saíram."""
        procurado = _sem_espacos(qual).rstrip(".")
        antes = len(self.regras)
        self.regras = [r for r in self.regras
                       if procurado != r.cabeca.nome
                       and procurado != _sem_espacos(r.texto).split(":-")[0]
                       and procurado != _sem_espacos(r.texto).rstrip(".")]
        return antes - len(self.regras)

    def adicionar_regra(self, regra):
        """Uma regra em AgentSpeak: adicionar_regra("tem_bateria :- bateria(B) & B >= 20.")."""
        self._adicionar_um("regra", regra, "regras")
        return self

    def _adicionar_um(self, o_que, texto, campo):
        from .asl import ErroASL, ler_texto
        programa = ler_texto(texto, "<" + self.nome + ">")
        partes = {"crencas": programa.crencas, "objetivos": programa.objetivos,
                  "regras": programa.regras, "planos": programa.planos}
        if len(partes[campo]) != 1 or any(lista for nome, lista in partes.items() if nome != campo):
            artigo = "uma" if o_que == "regra" else "um"
            raise ErroASL(f"adicionar_{o_que} recebe {artigo} {o_que} só; para mais coisas, use adicionar_asl: "
                          + " ".join(texto.split()))
        programa.instalar(self)

    def para_asl(self):
        """O agente como texto AgentSpeak: crenças (as dele, não as percebidas), regras, objetivos
        e planos. É o que salvar_asl grava; ler_asl lê de volta o mesmo agente."""
        linhas = ["// agente " + self.nome + " (gerado por salvar_asl)"]
        crencas = [c.texto() + "." for c in self.crencas.todas() if c.fonte == "eu"]
        regras = [r.texto for r in self.regras]
        objetivos = ["!" + o.texto() + "." for o in self.listar_objetivos()]
        planos = []
        for plano in self.planos:
            if plano.texto_original is None:
                planos.append("// montado em Python, sem texto AgentSpeak: " + plano.texto())
            else:
                planos.append(plano.texto_original)
        for grupo in (crencas, regras, objetivos, planos):
            if grupo:
                linhas.append("")
                linhas.extend(grupo)
        return "\n".join(linhas) + "\n"

    def salvar_asl(self, caminho):
        """Grava o agente num arquivo .asl (o mesmo formato de ler_asl). Devolve o caminho."""
        with open(caminho, "w", encoding="utf-8") as arquivo:
            arquivo.write(self.para_asl())
        return caminho

    # ----- montar o agente --------------------------------------------------------

    def adicionar_crenca(self, crenca):
        """Se a crença é nova, gera o evento +crença. Devolve True se era nova."""
        crenca = _literal(crenca)
        if not self.crencas.adicionar(crenca):
            return False
        self.eventos.append(Evento(ADICIONOU_CRENCA, crenca))
        return True

    def remover_crenca(self, padrao):
        """Remove a primeira crença que encaixa e gera o evento -crença. Devolve True se removeu."""
        removida = self.crencas.remover(_literal(padrao))
        if removida is None:
            return False
        self.eventos.append(Evento(REMOVEU_CRENCA, removida))
        return True

    def adicionar_objetivo(self, objetivo):
        """Pede ao agente que alcance o objetivo (gera +!objetivo, que cria uma intenção nova)."""
        self.eventos.append(Evento(NOVO_OBJETIVO, _literal(objetivo)))

    def desistir(self, objetivo):
        """Larga todas as intenções que estão tentando alcançar o objetivo (.drop_intention do Jason).

        Aceita variáveis: desistir(Crenca("ir_para", ["_"])) larga qualquer ir_para.
        Devolve quantas intenções foram largadas.
        """
        objetivo = _literal(objetivo)
        antes = len(self.intencoes)
        self.intencoes = [i for i in self.intencoes if not self._persegue(i, objetivo)]
        return antes - len(self.intencoes)

    # ----- comunicação ------------------------------------------------------------
    def contar(self, destino, crenca):
        """Faz o agente 'destino' acreditar na crença: contar("dono", "casa_limpa").
        Devolve False se não deu para entregar."""
        if self.ambiente is None:
            return False
        return self.ambiente.entregar(self, destino, _literal(crenca))

    def receber(self, crenca, remetente):
        """Chamado pelo ambiente: guarda a crença com a fonte = quem mandou."""
        crenca = _literal(crenca)
        self.anotar("recebeu " + crenca.texto() + " de " + remetente)
        self.adicionar_crenca(Crenca(crenca.predicado, crenca.argumentos, remetente))

    # ----- percepção --------------------------------------------------------------
    def atualizar_percepcoes(self, percepcoes):
        """O que não é mais percebido sai da base; o que é novo entra (cada mudança gera evento)."""
        for crenca in self.crencas.todas():
            if crenca.fonte == "percepcao" and not any(crenca.mesma_que(p) for p in percepcoes):
                self.remover_crenca(crenca)
        for p in percepcoes:
            self.adicionar_crenca(Crenca(p.predicado, p.argumentos, "percepcao"))

    # ----- o ciclo ----------------------------------------------------------------
    def ciclo(self):
        if self.ambiente is not None:
            self.atualizar_percepcoes([_literal(p) for p in self.ambiente.perceber(self)])
        self._tratar_eventos()
        self._executar_intencoes()

    def ocupado(self):
        """Ainda tem algo a fazer? (eventos na fila ou intenções em andamento)"""
        return len(self.eventos) > 0 or len(self.intencoes) > 0

    def planos_aplicaveis(self, evento):
        """Planos cujo gatilho encaixa no evento E cujo contexto vale agora, na ordem do código."""
        opcoes = []
        for plano in self.planos:
            if plano.gatilho.tipo != evento.tipo:
                continue
            ligacoes = unificar(plano.gatilho.literal, evento.literal, {})
            if ligacoes is not None and plano.fonte is not None:
                # +b[source(F)]: a fonte também tem que encaixar (F pode ser variável)
                ligacoes = unificar(Crenca("fonte", [plano.fonte]), Crenca("fonte", [evento.literal.fonte]),
                                    ligacoes)
            if ligacoes is None:
                continue
            ligacoes = plano.contexto(self.crencas, ligacoes)
            if ligacoes is not None:
                opcoes.append(Opcao(plano, ligacoes))
        return opcoes

    def _primeiro_aplicavel(self, evento):
        opcoes = self.planos_aplicaveis(evento)
        return opcoes[0] if opcoes else None

    # ----- passo 2: tratar os eventos ------------------------------------------------
    def _tratar_eventos(self):
        """Trata os eventos que estão na fila agora; os que nascerem depois ficam para o próximo ciclo."""
        for _ in range(len(self.eventos)):
            evento = self.eventos.popleft()
            intencao = self._nova_intencao()
            self._empilhar_plano(intencao, evento)
            if intencao.quadros:
                self.intencoes.append(intencao)

    def _nova_intencao(self):
        self._ultimo_id += 1
        return Intencao(self._ultimo_id)

    def _empilhar_plano(self, intencao, evento):
        """Escolhe o primeiro plano aplicável e o põe em cima da intenção.

        Objetivo sem plano é uma falha (-!g); crença sem plano é só descartada.
        """
        opcao = self._primeiro_aplicavel(evento)
        if opcao is not None:
            self.anotar(evento.texto() + " -> plano " + str(opcao.plano.numero))
            intencao.quadros.append(Quadro(opcao.plano, opcao.ligacoes, evento))
        elif evento.tipo == NOVO_OBJETIVO:
            self.anotar("sem plano para " + evento.texto())
            self._tratar_falha(intencao, evento.literal)

    # ----- passo 3: avançar as intenções até uma ação ----------------------------------
    def _executar_intencoes(self):
        self._passos_neste_ciclo = 0
        for _ in range(len(self.intencoes)):          # cada intenção tem a vez uma vez por ciclo
            if not self.intencoes:
                return                                # um desistir pode ter largado todas
            intencao = self.intencoes.pop(0)          # sai da frente da fila...
            agiu = self._avancar_ate_agir(intencao)
            if intencao.quadros:
                self.intencoes.append(intencao)       # ...e volta no fim (round-robin)
            if agiu:
                return                                # um corpo, uma ação por ciclo

    def _avancar_ate_agir(self, intencao):
        """Executa passos desta intenção até uma ação no ambiente. True se agiu."""
        while self._passos_neste_ciclo < MAXIMO_DE_PASSOS_POR_CICLO:
            self._tirar_quadros_terminados(intencao)
            if not intencao.quadros:
                return False                          # a intenção acabou
            self._passos_neste_ciclo += 1
            if self._executar_passo(intencao):
                return True
        return False

    def _tirar_quadros_terminados(self, intencao):
        while intencao.quadros and intencao.quadros[-1].terminou():
            intencao.quadros.pop()

    def _executar_passo(self, intencao):
        """Executa o próximo passo do plano do topo. Devolve True se foi uma ação no ambiente."""
        quadro = intencao.quadros[-1]
        passo = quadro.plano.corpo[quadro.proximo]
        quadro.proximo += 1
        if passo.tipo == "interno":
            return self._executar_interno(intencao, quadro, passo)
        literal = substituir(passo.literal, quadro.ligacoes)

        deu_certo = True
        if passo.tipo == "fazer":
            deu_certo = self.ambiente is not None and self.ambiente.executar(self, literal)
        elif passo.tipo == "+":
            self.adicionar_crenca(literal)
        elif passo.tipo == "-":
            self.remover_crenca(literal)              # remover o que não existe não é erro
        elif passo.tipo == "esquecer_todas":
            self.esquecer_todas(literal)
        elif passo.tipo == "!":
            self._alcancar(intencao, literal)
        elif passo.tipo == "desistir":
            self.desistir(literal)
            if self._persegue(intencao, literal):
                intencao.quadros.clear()              # desistiu do próprio objetivo
            self.anotar("desistiu de " + literal.texto())
        else:  # "contar"
            deu_certo = self.contar(passo.destino, literal)

        if not deu_certo:
            self.anotar("a acao " + literal.texto() + " falhou")
            self._falhar_quadro_do_topo(intencao)
        return passo.tipo == "fazer"

    def _executar_interno(self, intencao, quadro, passo):
        """Passo 'interno': a função decide; as ligações que ela devolve valem dali em diante."""
        ligacoes = passo.funcao(self, quadro.ligacoes)
        if ligacoes is None:
            self.anotar("a acao " + passo.literal.texto() + " falhou")
            self._falhar_quadro_do_topo(intencao)
        else:
            quadro.ligacoes = ligacoes
        return False                                  # não é ação no ambiente: não gasta o ciclo

    def _alcancar(self, intencao, objetivo):
        """!g: o plano de g vai para cima desta mesma intenção, já neste ciclo."""
        topo = intencao.quadros[-1]
        if topo.terminou() and topo.evento.literal.predicado == objetivo.predicado:
            # "+!g <- ...; !g." (repetir até conseguir): o plano velho já acabou e
            # seria só lixo na pilha. Tirando, o laço pode rodar a partida toda.
            intencao.quadros.pop()
        self._empilhar_plano(intencao, Evento(NOVO_OBJETIVO, objetivo))

    def _persegue(self, intencao, objetivo):
        """A intenção está tentando alcançar este objetivo (em qualquer nível da pilha)?"""
        for quadro in intencao.quadros:
            if quadro.evento.tipo == NOVO_OBJETIVO and unificar(objetivo, quadro.evento.literal, {}) is not None:
                return True
        return False

    # ----- falhas -------------------------------------------------------------------
    def _falhar_quadro_do_topo(self, intencao):
        """O plano de cima falhou: se ele perseguia um objetivo g, o objetivo g falhou."""
        quadro = intencao.quadros.pop()
        if quadro.evento.tipo == NOVO_OBJETIVO:
            self._tratar_falha(intencao, quadro.evento.literal)
        else:
            self.anotar("intencao abandonada")
            intencao.quadros.clear()

    def _tratar_falha(self, intencao, objetivo):
        """Procura um plano -!objetivo. Se não há, a falha sobe para o plano que pediu o objetivo."""
        evento = Evento(OBJETIVO_FALHOU, objetivo)
        opcao = self._primeiro_aplicavel(evento)
        if opcao is not None:
            self.anotar(evento.texto() + " -> plano " + str(opcao.plano.numero))
            intencao.quadros.append(Quadro(opcao.plano, opcao.ligacoes, evento))
            return
        self.anotar("ninguem trata " + evento.texto())
        if intencao.quadros:
            self._falhar_quadro_do_topo(intencao)
        else:
            self.anotar("intencao abandonada")

    # ----- rastro -----------------------------------------------------------------
    def anotar(self, texto):
        if self.mostrar_rastro:
            print("  [" + self.nome + "] " + texto)


def _sem_espacos(texto):
    """'+!limpar( C )' -> '+!limpar(C)': para comparar textos sem ligar para os espaços."""
    return "".join(str(texto).split())


def _literal(valor):
    """Aceita Crenca ou texto em AgentSpeak ("estoque(leite, 20)")."""
    if isinstance(valor, str):
        from .asl import ler_literal
        return ler_literal(valor)
    return valor
