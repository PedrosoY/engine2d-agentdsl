#include "bdi/ambiente.hpp"

#include <iostream>

#include "bdi/asl.hpp"

namespace bdi {

// ----- o que o seu programa escreve (padrões) -------------------------------------------

std::vector<Crenca> Ambiente::perceber(Agente&) {
    return {};
}

// Chama o método registrado com o nome da ação: aspirar(sala) -> aspirar(agente, "sala").
bool Ambiente::executar(Agente& agente, const Crenca& acao) {
    auto achado = metodos_.find(acao.predicado);
    if (achado == metodos_.end() || achado->second.quantos_argumentos != acao.argumentos.size()) {
        std::cout << "  [" << agente.nome << "] o ambiente nao tem a acao " << acao.predicado << "\n";
        return false;
    }
    return achado->second.chamar(agente, acao.argumentos);
}

// ----- agentes ------------------------------------------------------------------------

Agente& Ambiente::adicionar_agente(Agente& agente) {
    agentes.push_back(&agente);
    agente.ambiente = this;
    verificar_acoes(agente);
    return agente;
}

Agente& Ambiente::criar_agente(const std::string& nome, const std::string& arquivo_asl, bool rastro) {
    agentes_criados_.push_back(std::make_unique<Agente>(asl::ler_asl(arquivo_asl, nome, rastro)));
    return adicionar_agente(*agentes_criados_.back());
}

void Ambiente::verificar_acoes(const Agente& agente) const {
    for (const AcaoUsada& acao : agente.acoes_usadas) {
        auto achado = metodos_.find(acao.nome);
        if (achado == metodos_.end()) {
            throw asl::ErroASL(acao.onde + ": a acao " + acao.nome + " nao existe no ambiente "
                               "(registre no construtor: acao(\"" + acao.nome + "\", &SuaClasse::" +
                               acao.nome + "))");
        }
        if (achado->second.quantos_argumentos != acao.quantos_argumentos) {
            throw asl::ErroASL(acao.onde + ": a acao " + acao.nome + " tem " +
                               std::to_string(acao.quantos_argumentos) + " argumento(s) no .asl, mas o "
                               "metodo registrado recebe " +
                               std::to_string(achado->second.quantos_argumentos));
        }
    }
}

Agente* Ambiente::buscar_agente(const std::string& nome) {
    for (Agente* agente : agentes) {
        if (agente->nome == nome) {
            return agente;
        }
    }
    return nullptr;
}

// ----- métodos registrados -----------------------------------------------------------

bool Ambiente::tem_metodo(const std::string& nome) const {
    return metodos_.count(nome) > 0;
}

std::optional<bool> Ambiente::avaliar_condicao(Agente& agente, const std::string& nome,
                                               const std::vector<Termo>& argumentos) {
    auto achado = metodos_.find(nome);
    if (achado == metodos_.end() || achado->second.quantos_argumentos != argumentos.size()) {
        return std::nullopt;
    }
    return achado->second.chamar(agente, argumentos);
}

// ----- pronto para usar --------------------------------------------------------------

// Leva a mensagem de um agente a outro. false se o destino não existe.
bool Ambiente::entregar(Agente& remetente, const std::string& destino, const Crenca& crenca) {
    Agente* agente = buscar_agente(destino);
    if (agente == nullptr) {
        return false;
    }
    agente->receber(crenca, remetente.nome);
    return true;
}

// Roda um ciclo de cada agente por vez, até ninguém ter mais nada a fazer.
int Ambiente::rodar(int maximo_de_ciclos) {
    for (int ciclo = 1; ciclo <= maximo_de_ciclos; ciclo++) {
        ciclo_atual = ciclo;
        for (Agente* agente : agentes) {
            agente->ciclo();
        }
        bool alguem_ocupado = false;
        for (Agente* agente : agentes) {
            if (agente->ocupado()) {
                alguem_ocupado = true;
            }
        }
        if (!alguem_ocupado) {
            return ciclo;
        }
    }
    return maximo_de_ciclos;
}

}  // namespace bdi
