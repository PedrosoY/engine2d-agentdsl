"""Roda os exemplos nas duas linguagens e confere se a saída é igual.

1. o robô de limpeza e a sorveteria (mundos simulados por nós);
2. o jogador do RoboCup contra o servidor falso (ferramentas/servidor_robocup_falso.py).

Os dois lados leem os mesmos agentes/*.asl. Compile o C++ antes (veja o README).
Uso:   python comparar_saidas.py
"""

import os
import subprocess
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
PASTA_PY = os.path.join(AQUI, "python", "exemplos")
SERVIDOR_FALSO = os.path.join(AQUI, "ferramentas", "servidor_robocup_falso.py")


def executavel_cpp(nome):
    """Acha o executável compilado (g++, CMake ou Visual Studio); se houver mais de um, o mais novo."""
    pasta = os.path.join(AQUI, "cpp", "build")
    achados = [os.path.join(pasta, candidato)
               for candidato in [nome + ".exe", nome, os.path.join("Debug", nome + ".exe"),
                                 os.path.join("Release", nome + ".exe")]
               if os.path.isfile(os.path.join(pasta, candidato))]
    return max(achados, key=os.path.getmtime) if achados else None


def rodar(comando):
    # roda de dentro de cpp/: é de lá que um executável sem PASTA_AGENTES acha ../agentes
    return subprocess.run(comando, capture_output=True, text=True, timeout=120,
                          cwd=os.path.join(AQUI, "cpp")).stdout.splitlines()


def rodar_com_servidor_falso(comando):
    """Sobe o servidor falso, roda o jogador e devolve a saída do jogador."""
    servidor = subprocess.Popen([sys.executable, SERVIDOR_FALSO, "--ciclos", "400"],
                                stdout=subprocess.DEVNULL)
    time.sleep(1)                       # tempo para o servidor abrir a porta
    try:
        return rodar(comando)
    finally:
        servidor.wait(timeout=30)


def comparar(titulo, saida_py, saida_cpp):
    if saida_py == saida_cpp:
        print(f"{titulo}: IGUAIS ({len(saida_py)} linhas)")
        return True
    for numero, (a, b) in enumerate(zip(saida_py, saida_cpp), start=1):
        if a != b:
            print(f"{titulo}: linha {numero} diferente\n  python: {a}\n  c++:    {b}")
            break
    print(f"{titulo}: DIFERENTES (python {len(saida_py)} linhas, c++ {len(saida_cpp)} linhas)")
    return False


def main():
    tudo_igual = True
    for nome in ["robo_limpeza", "sorveteria", "robocup"]:
        executavel = executavel_cpp(nome)
        if executavel is None:
            print(f"{nome}: compile o C++ primeiro (não achei cpp/build/{nome})")
            tudo_igual = False
            continue
        comando_py = [sys.executable, os.path.join(PASTA_PY, nome + ".py")]
        if nome == "robocup":
            saida_py = rodar_com_servidor_falso(comando_py)
            saida_cpp = rodar_com_servidor_falso([executavel])
        else:
            saida_py = rodar(comando_py)
            saida_cpp = rodar([executavel])
        tudo_igual = comparar(nome, saida_py, saida_cpp) and tudo_igual
    return 0 if tudo_igual else 1


if __name__ == "__main__":
    sys.exit(main())
