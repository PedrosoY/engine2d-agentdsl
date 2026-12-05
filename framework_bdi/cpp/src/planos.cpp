#include "bdi/planos.hpp"

namespace bdi {

Passo fazer(const std::string& nome, const std::vector<Termo>& argumentos) {
    return Passo("fazer", Crenca(nome, argumentos));
}

Passo crer(const std::string& predicado, const std::vector<Termo>& argumentos) {
    return Passo("+", Crenca(predicado, argumentos));
}

Passo esquecer(const std::string& predicado, const std::vector<Termo>& argumentos) {
    return Passo("-", Crenca(predicado, argumentos));
}

Passo alcancar(const std::string& objetivo, const std::vector<Termo>& argumentos) {
    return Passo("!", Crenca(objetivo, argumentos));
}

Passo desistir(const std::string& objetivo, const std::vector<Termo>& argumentos) {
    return Passo("desistir", Crenca(objetivo, argumentos));
}

Passo contar_para(const std::string& destino, const std::string& predicado,
                  const std::vector<Termo>& argumentos) {
    return Passo("contar", Crenca(predicado, argumentos), destino);
}

std::optional<Ligacoes> sempre(const BaseDeCrencas&, const Ligacoes& ligacoes) {
    return ligacoes;
}

Passo interno(const std::string& nome, FuncaoInterna funcao) {
    Passo passo("interno", Crenca(nome));
    passo.funcao = funcao;
    return passo;
}

static std::string descrever_passo(const Passo& passo) {
    if (passo.tipo == "fazer" || passo.tipo == "interno") {
        return passo.literal.texto();
    }
    if (passo.tipo == "contar") {
        return ".send(" + passo.destino + ", tell, " + passo.literal.texto() + ")";
    }
    if (passo.tipo == "desistir") {
        return ".drop_intention(" + passo.literal.texto() + ")";
    }
    if (passo.tipo == "esquecer_todas") {
        return ".abolish(" + passo.literal.texto() + ")";
    }
    return passo.tipo + passo.literal.texto();
}

std::string Plano::texto() const {
    if (!texto_original.empty()) {
        return texto_original;
    }
    std::string resultado = gatilho.texto();
    if (fonte) {
        resultado += "[source(" + fonte->para_texto() + ")]";
    }
    using FuncaoDeContexto = std::optional<Ligacoes> (*)(const BaseDeCrencas&, const Ligacoes&);
    const FuncaoDeContexto* alvo = contexto.target<FuncaoDeContexto>();
    if (alvo == nullptr || *alvo != &sempre) {
        resultado += " : contexto";             // (o nome da função não existe em tempo de execução)
    }
    for (size_t i = 0; i < corpo.size(); i++) {
        resultado += (i == 0 ? " <- " : "; ") + descrever_passo(corpo[i]);
    }
    return resultado + ".";
}

}  // namespace bdi
