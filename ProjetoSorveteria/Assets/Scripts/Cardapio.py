"""Cardápio da sorveteria: sabores, caldas, coberturas, ícones, preços e o que a DSL conhece (percepções e
nomes). Um sorvete passa por quatro etapas, nesta ordem: casquinha, sorvete, calda e cobertura."""
from agentdsl.interpretador import Simbolo
from engine2d.projeto import alvo_dsl, percepcao_dsl

SABORES = ["creme", "chocolate", "misto"]
CALDAS = ["morango", "caramelo"]
COBERTURAS = ["granulado", "cereja"]
BANCADAS = ["bancada1", "bancada2", "bancada3"]
ROBOS = ["robo1", "robo2", "robo3", "robo4", "robo5", "robo6"]

PASTA = "Assets/Sprites/Itens/"
ICONES = {"casquinha": PASTA + "casquinha.png", "estragado": PASTA + "estragado.png",
          "quebrada": PASTA + "quebrada.png",
          **{s: PASTA + f"sorvete_{s}.png" for s in SABORES},
          **{c: PASTA + f"calda_{c}.png" for c in CALDAS},
          **{c: PASTA + f"{c}.png" for c in COBERTURAS}}

# percepções: crenças que o JOGO coloca e tira dos agentes (a análise semântica precisa conhecer)
for nome, tipos in (("livre", ()), ("segurando", ()), ("estragado", ()), ("tem_pedido", ()),
                    ("tem_sorvete", ("atomo",)), ("tem_calda", ("atomo",)), ("tem_cobertura", ("atomo",)),
                    ("pedido_numero", ("num",)), ("pedido_sabor", ("atomo",)), ("pedido_calda", ("atomo",)),
                    ("pedido_cobertura", ("atomo",)),
                    ("esperando", ("num",)), ("meu_nome", ("atomo",)), ("anotou", ("num", "atomo", "atomo", "atomo")),
                    ("dinheiro", ("num",)), ("preco", ("atomo", "num")), ("robos", ("num",))):
    percepcao_dsl(nome, *tipos)
alvo_dsl(*ROBOS, "gerente", *SABORES, *CALDAS, *COBERTURAS, *BANCADAS, "nada", "robo")

# nomes de percepções (o painel Mentes separa o que o robô VÊ do que ele SABE)
PERCEPCOES_ROBO = {"livre", "segurando", "estragado", "tem_pedido", "tem_sorvete", "tem_calda", "tem_cobertura",
                   "pedido_numero", "pedido_sabor", "pedido_calda", "pedido_cobertura", "esperando", "anotou", "meu_nome",
                   "dinheiro", "preco", "robos"}

# frases curtas que o painel Mentes mostra ao lado de cada crença
LEGENDAS = {"livre": "mãos vazias", "segurando": "segura uma casquinha", "estragado": "o sorvete na mão estragou",
            "tem_pedido": "sabe o pedido do cliente que vai atender", "tem_sorvete": "sorvete na casquinha",
            "tem_calda": "calda na casquinha", "tem_cobertura": "cobertura na casquinha",
            "pedido_numero": "número do cliente", "pedido_sabor": "sabor pedido", "pedido_calda": "calda pedida",
            "pedido_cobertura": "cobertura pedida", "esperando": "clientes esperando na fila",
            "meu_nome": "o próprio nome", "anotou": "clientes que já falaram o pedido a ELE",
            "dinheiro": "dinheiro no caixa", "preco": "preço", "robos": "robôs na loja"}


def atomo(nome: str) -> Simbolo:
    return Simbolo(nome)


def texto(v) -> str:
    """Valor vindo da DSL (Simbolo, número ou texto) como texto simples."""
    return v.nome if isinstance(v, Simbolo) else str(v)


def novo_item(pedido=None) -> dict:
    """Uma casquinha na mão do robô. ``pedido`` é o cliente para quem ela vai (viaja com o sorvete)."""
    return {"sabor": None, "calda": None, "cobertura": None, "estragado": False, "pedido": pedido}


def icone_item(item: dict) -> str:
    if item["estragado"]:
        return ICONES["estragado"]
    return ICONES[item["sabor"]] if item["sabor"] else ICONES["casquinha"]


def confere(item: dict, pedido: dict) -> bool:
    """O sorvete é exatamente o que o cliente pediu?"""
    return (not item["estragado"] and item["sabor"] == pedido["sabor"] and item["calda"] == pedido["calda"]
            and item["cobertura"] == pedido["cobertura"])


def valor_base(pedido: dict) -> int:
    return 6 + (3 if pedido["calda"] else 0) + (3 if pedido["cobertura"] else 0)


def descrever_pedido(pedido: dict) -> str:
    partes = [pedido["sabor"]]
    if pedido["calda"]:
        partes.append(f"calda de {pedido['calda']}")
    if pedido["cobertura"]:
        partes.append(pedido["cobertura"])
    return " + ".join(partes)


def ou_nada(v):
    return atomo(v if v else "nada")
