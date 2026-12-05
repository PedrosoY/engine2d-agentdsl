// Onde ficam os .asl dos exemplos: a pasta framework_bdi/agentes (a mesma da versão em Python).
// O CMake grava o caminho em PASTA_AGENTES; sem ele, procura a partir da pasta atual.
#pragma once

#include <fstream>
#include <string>

#ifndef PASTA_AGENTES
#define PASTA_AGENTES "../agentes/"
#endif

inline std::string arquivo_de_agente(const std::string& nome) {
    for (std::string pasta : {std::string(PASTA_AGENTES), std::string("../agentes/"),
                              std::string("../../agentes/"), std::string("agentes/")}) {
        if (std::ifstream(pasta + nome)) {
            return pasta + nome;
        }
    }
    return nome;   // ler_asl avisa que não achou
}
