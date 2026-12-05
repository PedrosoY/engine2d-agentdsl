"""Cardápio da sorveteria: sabores, coberturas, ícones e o que a DSL conhece (percepções e nomes)."""
from agentdsl.interpretador import Simbolo
from engine2d.projeto import alvo_dsl, percepcao_dsl

SABORES = ["creme", "chocolate", "misto"]
COBERTURAS = ["granulado", "cereja"]
ROBOS = ["robo1", "robo2", "robo3", "robo4", "robo5", "robo6"]

PASTA = "Assets/Sprites/Itens/"
ICONES = {"casquinha": PASTA + "casquinha.png", "estragado": PASTA + "estragado.png",
          "quebrada": PASTA + "quebrada.png",
          **{s: PASTA + f"sorvete_{s}.png" for s in SABORES},
          **{c: PASTA + f"{c}.png" for c in COBERTURAS}}

# percepções: crenças que o JOGO coloca e tira dos agentes (a análise semântica precisa conhecer)
for nome, tipos in (("livre", ()), ("segurando", ()), ("estragado", ()), ("tem_pedido", ()),
                    ("tem_sorvete", ("atomo",)), ("tem_cobertura", ("atomo",)),
                    ("pedido_sabor", ("atomo",)), ("pedido_cobertura", ("atomo",)),
                    ("fila", ("num",)), ("bancada_cheia", ()),
                    ("anotou", ("num", "atomo", "atomo")), ("esperando", ("num",)),
                    ("dinheiro", ("num",)), ("preco", ("atomo", "num")), ("robos", ("num",))):
    percepcao_dsl(nome, *tipos)
alvo_dsl(*ROBOS, "gerente", *SABORES, *COBERTURAS, "nada", "robo")   # nomes que valem como argumento


def atomo(nome: str) -> Simbolo:
    return Simbolo(nome)


def texto(v) -> str:
    """Valor vindo da DSL (Simbolo, número ou texto) como texto simples."""
    return v.nome if isinstance(v, Simbolo) else str(v)


def novo_item(pedido=None) -> dict:
    """Uma casquinha na mão do robô. ``pedido`` é o cliente para quem ela vai (viaja com o sorvete)."""
    return {"sabor": None, "cobertura": None, "estragado": False, "pedido": pedido}


def icone_item(item: dict) -> str:
    if item["estragado"]:
        return ICONES["estragado"]
    return ICONES[item["sabor"]] if item["sabor"] else ICONES["casquinha"]


def confere(item: dict, pedido: dict) -> bool:
    """O sorvete é exatamente o que o cliente pediu?"""
    return (not item["estragado"] and item["sabor"] == pedido["sabor"]
            and item["cobertura"] == pedido["cobertura"])


def descrever_pedido(pedido: dict) -> str:
    return pedido["sabor"] + (f" + {pedido['cobertura']}" if pedido["cobertura"] else "")
