#include "bdi/crencas.hpp"

#include <cctype>
#include <cmath>
#include <sstream>

namespace bdi {

bool Termo::eh_variavel() const {
    if (eh_numero || texto.empty()) {
        return false;
    }
    return std::isupper(static_cast<unsigned char>(texto[0])) || texto[0] == '_';
}

std::string Termo::para_texto() const {
    if (!eh_numero) {
        return texto;
    }
    // número inteiro aparece sem ".0", igual ao Python
    if (numero == std::floor(numero) && std::fabs(numero) < 1e15) {
        return std::to_string(static_cast<long long>(numero));
    }
    std::ostringstream saida;
    saida << numero;
    return saida.str();
}

bool termos_iguais(const Termo& a, const Termo& b) {
    if (a.eh_numero != b.eh_numero) {
        return false;
    }
    return a.eh_numero ? a.numero == b.numero : a.texto == b.texto;
}

std::string Crenca::texto() const {
    if (argumentos.empty()) {
        return predicado;
    }
    std::string saida = predicado + "(";
    for (size_t i = 0; i < argumentos.size(); i++) {
        if (i > 0) {
            saida += ", ";
        }
        saida += argumentos[i].para_texto();
    }
    return saida + ")";
}

bool Crenca::mesma_que(const Crenca& outra) const {
    if (predicado != outra.predicado || argumentos.size() != outra.argumentos.size()) {
        return false;
    }
    for (size_t i = 0; i < argumentos.size(); i++) {
        if (!termos_iguais(argumentos[i], outra.argumentos[i])) {
            return false;
        }
    }
    return true;
}

std::optional<Ligacoes> unificar(const Crenca& padrao, const Crenca& crenca, const Ligacoes& ligacoes) {
    if (padrao.predicado != crenca.predicado || padrao.argumentos.size() != crenca.argumentos.size()) {
        return std::nullopt;
    }
    // Trabalhamos numa cópia: quem chamou pode tentar outra crença com as ligações originais.
    Ligacoes resultado = ligacoes;
    for (size_t i = 0; i < padrao.argumentos.size(); i++) {
        const Termo& termo = padrao.argumentos[i];
        const Termo& valor = crenca.argumentos[i];
        if (!termo.eh_numero && termo.texto == "_") {
            continue;                                   // variável anônima: aceita qualquer coisa
        }
        if (termo.eh_variavel()) {
            auto ja_ligada = resultado.find(termo.texto);
            if (ja_ligada == resultado.end()) {
                resultado.emplace(termo.texto, valor);  // primeira vez: a variável ganha o valor
            } else if (!termos_iguais(ja_ligada->second, valor)) {
                return std::nullopt;                    // já tinha outro valor: não encaixa
            }
        } else if (!termos_iguais(termo, valor)) {
            return std::nullopt;
        }
    }
    return resultado;
}

Crenca substituir(const Crenca& literal, const Ligacoes& ligacoes) {
    Crenca novo = literal;
    for (Termo& termo : novo.argumentos) {
        if (termo.eh_variavel() && ligacoes.count(termo.texto) > 0) {
            termo = ligacoes.at(termo.texto);
        }
    }
    return novo;
}

bool BaseDeCrencas::adicionar(const Crenca& crenca) {
    if (contem(crenca)) {
        return false;
    }
    crencas_.push_back(crenca);
    return true;
}

std::optional<Crenca> BaseDeCrencas::remover(const Crenca& padrao) {
    for (size_t i = 0; i < crencas_.size(); i++) {
        if (unificar(padrao, crencas_[i], {})) {
            Crenca removida = crencas_[i];
            crencas_.erase(crencas_.begin() + i);
            return removida;
        }
    }
    return std::nullopt;
}

bool BaseDeCrencas::contem(const Crenca& crenca) const {
    for (const Crenca& c : crencas_) {
        if (c.mesma_que(crenca)) {
            return true;
        }
    }
    return false;
}

std::optional<Crenca> BaseDeCrencas::buscar(const Crenca& padrao, const Ligacoes& ligacoes) const {
    for (const Crenca& crenca : crencas_) {
        if (unificar(padrao, crenca, ligacoes)) {
            return crenca;
        }
    }
    return std::nullopt;
}

std::vector<Ligacoes> BaseDeCrencas::consultar(const Crenca& padrao, const Ligacoes& ligacoes) const {
    std::vector<Ligacoes> respostas;
    for (const Crenca& crenca : crencas_) {
        std::optional<Ligacoes> resultado = unificar(padrao, crenca, ligacoes);
        if (resultado) {
            respostas.push_back(*resultado);
        }
    }
    return respostas;
}

std::optional<Ligacoes> BaseDeCrencas::consultar_primeiro(const Crenca& padrao, const Ligacoes& ligacoes) const {
    std::vector<Ligacoes> respostas = consultar(padrao, ligacoes);
    if (respostas.empty()) {
        return std::nullopt;
    }
    return respostas[0];
}

std::ostream& operator<<(std::ostream& saida, const Termo& termo) {
    return saida << termo.para_texto();
}

std::ostream& operator<<(std::ostream& saida, const Crenca& crenca) {
    saida << crenca.texto();
    if (crenca.fonte != "eu") {
        saida << "[source(" << crenca.fonte << ")]";
    }
    return saida;
}

}  // namespace bdi
