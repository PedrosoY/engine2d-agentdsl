#include "bdi/asl.hpp"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <fstream>
#include <iostream>
#include <set>
#include <sstream>

#include "bdi/ambiente.hpp"

namespace bdi {
namespace asl {

namespace {

// =============================================================================================
// 1. LEXER: texto -> tokens
// =============================================================================================
const std::vector<std::string> SIMBOLOS = {
    "\\==", "<-", ":-", "-+", "!!", "<=", ">=", "==",
    "+", "-", "*", "/", "(", ")", "[", "]", ",", ";", ":", "&", "|", "=", "<", ">",
    "!", ".", "@", "?"};

struct Token {
    std::string tipo;       // "atomo", "var", "numero", "texto", "simbolo" ou "fim"
    std::string texto;
    int linha = 0;
    int coluna = 0;
    bool colado = false;    // true se não há espaço antes (para .send e math.abs)
    size_t posicao = 0;     // onde começa no texto do arquivo
};

// Letras e dígitos. Bytes >= 128 (acentos em UTF-8) contam como letra minúscula.
bool eh_letra(char c) {
    unsigned char u = static_cast<unsigned char>(c);
    return u >= 128 || std::isalpha(u) || c == '_';
}
bool eh_digito(char c) {
    return std::isdigit(static_cast<unsigned char>(c)) != 0;
}
bool eh_maiuscula(char c) {
    unsigned char u = static_cast<unsigned char>(c);
    return u < 128 && std::isupper(u);
}

std::vector<Token> separar_tokens(const std::string& fonte, const std::string& arquivo) {
    std::vector<Token> tokens;
    size_t i = 0, inicio_da_linha = 0;
    int linha = 1;
    bool colado = false;
    auto lugar = [&](int coluna) {
        return arquivo + ":" + std::to_string(linha) + ":" + std::to_string(coluna) + ": ";
    };
    while (i < fonte.size()) {
        char c = fonte[i];
        if (c == '\n') {
            linha++;
            inicio_da_linha = i + 1;
            i++;
            colado = false;
            continue;
        }
        if (c == ' ' || c == '\t' || c == '\r') {
            i++;
            colado = false;
            continue;
        }
        if (fonte.compare(i, 2, "//") == 0) {
            while (i < fonte.size() && fonte[i] != '\n') {
                i++;
            }
            continue;
        }
        if (fonte.compare(i, 2, "/*") == 0) {
            size_t fim = fonte.find("*/", i + 2);
            if (fim == std::string::npos) {
                throw ErroASL(arquivo + ":" + std::to_string(linha) + ": comentario /* sem */");
            }
            for (size_t k = i; k < fim; k++) {
                if (fonte[k] == '\n') {
                    linha++;
                    inicio_da_linha = k + 1;
                }
            }
            i = fim + 2;
            colado = false;
            continue;
        }
        int coluna = static_cast<int>(i - inicio_da_linha + 1);
        Token token;
        token.linha = linha;
        token.coluna = coluna;
        token.colado = colado;
        token.posicao = i;
        if (eh_letra(c)) {
            size_t j = i;
            while (j < fonte.size() && (eh_letra(fonte[j]) || eh_digito(fonte[j]))) {
                j++;
            }
            token.texto = fonte.substr(i, j - i);
            token.tipo = (eh_maiuscula(c) || c == '_') ? "var" : "atomo";
            i = j;
        } else if (eh_digito(c)) {
            size_t j = i;
            while (j < fonte.size() && eh_digito(fonte[j])) {
                j++;
            }
            if (j + 1 < fonte.size() && fonte[j] == '.' && eh_digito(fonte[j + 1])) {
                j++;
                while (j < fonte.size() && eh_digito(fonte[j])) {
                    j++;
                }
            }
            token.tipo = "numero";
            token.texto = fonte.substr(i, j - i);
            i = j;
        } else if (c == '"') {
            size_t j = i + 1;
            while (j < fonte.size() && fonte[j] != '"' && fonte[j] != '\n') {
                j++;
            }
            if (j >= fonte.size() || fonte[j] != '"') {
                throw ErroASL(lugar(coluna) + "texto sem as aspas do fim");
            }
            token.tipo = "texto";
            token.texto = fonte.substr(i + 1, j - i - 1);
            i = j + 1;
        } else {
            std::string simbolo;
            for (const std::string& candidato : SIMBOLOS) {
                if (fonte.compare(i, candidato.size(), candidato) == 0) {
                    simbolo = candidato;
                    break;
                }
            }
            if (simbolo.empty()) {
                throw ErroASL(lugar(coluna) + "caractere inesperado '" + std::string(1, c) + "'");
            }
            token.tipo = "simbolo";
            token.texto = simbolo;
            i += simbolo.size();
        }
        tokens.push_back(token);
        colado = true;
    }
    Token fim;
    fim.tipo = "fim";
    fim.texto = "fim do arquivo";
    fim.linha = linha;
    fim.coluna = 1;
    fim.posicao = fonte.size();
    tokens.push_back(fim);
    return tokens;
}

// =============================================================================================
// 2. PARSER: tokens -> árvore
// =============================================================================================
std::shared_ptr<No> novo(No::Tipo tipo, const std::string& texto = "", int linha = 0) {
    auto no = std::make_shared<No>();
    no->tipo = tipo;
    no->texto = texto;
    no->linha = linha;
    return no;
}

NoPtr dois(No::Tipo tipo, const std::string& operador, NoPtr esquerda, NoPtr direita) {
    auto no = novo(tipo, operador);
    no->filhos = {esquerda, direita};
    return no;
}

NoPtr numero(double valor) {
    auto no = novo(No::NUMERO);
    no->numero = valor;
    return no;
}

const std::set<std::string> ACOES_INTERNAS = {".print", ".send", ".broadcast", ".drop_intention",
                                              ".my_name", ".fail", ".abolish"};
const std::set<std::string> COMPARADORES = {"<", "<=", ">", ">=", "==", "\\==", "="};

class Parser {
public:
    Parser(std::vector<Token> tokens, std::string arquivo, std::string fonte)
        : tokens_(std::move(tokens)), arquivo_(std::move(arquivo)), fonte_(std::move(fonte)) {}

    // ----- ajudantes -----------------------------------------------------------------
    const Token& atual(size_t adiante = 0) const {
        return tokens_[std::min(posicao_ + adiante, tokens_.size() - 1)];
    }
    bool eh(const std::string& texto, size_t adiante = 0) const {
        const Token& token = atual(adiante);
        return (token.tipo == "simbolo" || token.tipo == "atomo") && token.texto == texto;
    }
    Token avancar() {
        Token token = atual();
        posicao_++;
        return token;
    }
    ErroASL erro(const std::string& mensagem) const { return erro(mensagem, atual()); }
    ErroASL erro(const std::string& mensagem, const Token& token) const {
        return ErroASL(arquivo_ + ":" + std::to_string(token.linha) + ":" + std::to_string(token.coluna) +
                       ": " + mensagem + " (achei '" + token.texto + "')");
    }
    Token esperar(const std::string& texto, const std::string& mensagem) {
        if (!eh(texto)) {
            throw erro(mensagem);
        }
        return avancar();
    }
    bool no_fim() const { return atual().tipo == "fim"; }

    // ----- arquivo inteiro ---------------------------------------------------------------
    Programa programa() {
        Programa programa;
        programa.arquivo = arquivo_;
        while (!no_fim()) {
            if (eh("@") || eh("+") || eh("-")) {
                programa.planos.push_back(plano());
            } else if (eh("!")) {
                avancar();
                programa.objetivos.push_back(literal());
                esperar(".", "esperava '.' depois do objetivo inicial");
            } else if (atual().tipo == "atomo") {
                Token primeiro = atual();
                NoPtr cabeca = literal();
                if (eh(":-")) {
                    avancar();
                    auto regra = std::make_shared<Regra>();
                    regra->cabeca = cabeca;
                    regra->corpo = contexto();
                    Token ponto = esperar(".", "esperava '.' no fim da regra");
                    regra->texto = texto_entre(primeiro, ponto);
                    programa.regras.push_back(regra);
                } else {
                    esperar(".", "esperava '.' no fim da crenca");
                    programa.crencas.push_back(cabeca);
                }
            } else {
                throw erro("esperava uma crenca, um !objetivo ou um plano (+!g, +b...)");
            }
        }
        return programa;
    }

    PlanoLido plano() {
        Token primeiro = atual();
        PlanoLido lido;
        if (eh("@")) {
            avancar();
            lido.rotulo = avancar().texto;
        }
        Token inicio = avancar();                       // + ou -
        lido.tipo = inicio.texto;
        lido.linha = inicio.linha;
        if (eh("!")) {
            avancar();
            lido.tipo += "!";
        } else if (eh("?")) {
            throw erro("gatilhos de consulta (+?g) nao sao aceitos");
        }
        lido.gatilho = literal();
        if (eh(":")) {
            avancar();
            lido.contexto = contexto();
        }
        if (eh("<-")) {
            avancar();
            lido.corpo = corpo();
        }
        Token ponto = esperar(".", "esperava '.' no fim do plano");
        lido.texto = texto_entre(primeiro, ponto);
        return lido;
    }

    // O texto do arquivo do token primeiro até o ponto, numa linha só.
    std::string texto_entre(const Token& primeiro, const Token& ponto) const {
        std::istringstream palavras(fonte_.substr(primeiro.posicao, ponto.posicao + 1 - primeiro.posicao));
        std::string texto, palavra;
        while (palavras >> palavra) {
            texto += (texto.empty() ? "" : " ") + palavra;
        }
        return texto;
    }

    // ----- literal e expressões ------------------------------------------------------------
    NoPtr literal() {
        Token token = atual();
        if (token.tipo != "atomo") {
            throw erro("esperava um nome comecando com letra minuscula");
        }
        NoPtr expressao = primario();
        if (expressao->tipo != No::LITERAL) {
            throw erro("esperava um literal", token);
        }
        return expressao;
    }

    std::vector<NoPtr> argumentos() {
        esperar("(", "esperava '('");
        std::vector<NoPtr> lista;
        if (!eh(")")) {
            lista.push_back(expressao());
            while (eh(",")) {
                avancar();
                lista.push_back(expressao());
            }
        }
        esperar(")", "esperava ')' ou ','");
        return lista;
    }

    NoPtr expressao() {
        NoPtr esquerda = produto();
        while (eh("+") || eh("-")) {
            std::string operador = avancar().texto;
            esquerda = dois(No::CONTA, operador, esquerda, produto());
        }
        return esquerda;
    }

    NoPtr produto() {
        NoPtr esquerda = unario();
        while (eh("*") || eh("/") || eh("div") || eh("mod")) {
            std::string operador = avancar().texto;
            esquerda = dois(No::CONTA, operador, esquerda, unario());
        }
        return esquerda;
    }

    NoPtr unario() {
        if (eh("-")) {
            avancar();
            return dois(No::CONTA, "-", numero(0), unario());
        }
        return primario();
    }

    NoPtr primario() {
        Token token = atual();
        if (token.tipo == "numero") {
            avancar();
            return numero(std::stod(token.texto));
        }
        if (token.tipo == "texto") {
            avancar();
            return novo(No::TEXTO, token.texto);
        }
        if (token.tipo == "var") {
            avancar();
            return novo(No::VARIAVEL, token.texto);
        }
        if (eh("(")) {
            avancar();
            NoPtr dentro = expressao();
            esperar(")", "esperava ')'");
            return dentro;
        }
        if (token.tipo == "atomo") {
            avancar();
            std::string nome = token.texto;
            // math.abs: nome, ponto e nome, tudo colado
            if (eh(".") && atual().colado && atual(1).tipo == "atomo" && atual(1).colado) {
                avancar();
                nome += "." + avancar().texto;
                auto funcao = novo(No::FUNCAO, nome, token.linha);
                funcao->filhos = argumentos();
                return funcao;
            }
            auto literal = novo(No::LITERAL, nome, token.linha);
            if (eh("(") && atual().colado) {
                literal->filhos = argumentos();
            }
            if (eh("[") && atual().colado) {
                avancar();
                if (!eh("source")) {
                    throw erro("so a anotacao source(...) e aceita");
                }
                avancar();
                esperar("(", "esperava '(' depois de source");
                literal->fonte = primario();
                esperar(")", "esperava ')'");
                esperar("]", "esperava ']'");
            }
            return literal;
        }
        throw erro("esperava um valor (numero, \"texto\", Variavel ou nome)");
    }

    // ----- contexto -----------------------------------------------------------------------
    NoPtr contexto() {
        NoPtr esquerda = contexto_e();
        while (eh("|")) {
            avancar();
            esquerda = dois(No::OU, "|", esquerda, contexto_e());
        }
        return esquerda;
    }

    NoPtr contexto_e() {
        NoPtr esquerda = contexto_nao();
        while (eh("&")) {
            avancar();
            esquerda = dois(No::E, "&", esquerda, contexto_nao());
        }
        return esquerda;
    }

    NoPtr contexto_nao() {
        if (eh("not")) {
            avancar();
            auto nao = novo(No::NAO);
            nao->filhos = {contexto_nao()};
            return nao;
        }
        if (eh("(")) {
            avancar();
            NoPtr dentro = contexto();
            esperar(")", "esperava ')'");
            return dentro;
        }
        if (eh("true") || eh("false")) {
            auto constante = novo(No::CONSTANTE);
            constante->valor = avancar().texto == "true";
            return constante;
        }
        Token token = atual();
        NoPtr esquerda = expressao();
        if (atual().tipo == "simbolo" && COMPARADORES.count(atual().texto) > 0) {
            std::string operador = avancar().texto;
            return dois(No::COMPARACAO, operador, esquerda, expressao());
        }
        if (esquerda->tipo != No::LITERAL) {
            throw erro("esperava um literal ou uma comparacao (X > 3)", token);
        }
        return esquerda;
    }

    // ----- corpo --------------------------------------------------------------------------
    std::vector<PassoLido> corpo() {
        std::vector<PassoLido> passos;
        auto guardar = [&passos](const PassoLido& passo) {
            if (!passo.tipo.empty()) {
                passos.push_back(passo);
            }
        };
        guardar(passo());
        while (eh(";")) {
            avancar();
            guardar(passo());
        }
        return passos;
    }

    PassoLido passo() {
        Token token = atual();
        PassoLido lido;
        lido.linha = token.linha;
        for (const char* simbolo : {"!!", "!", "?", "-+", "+", "-"}) {
            if (eh(simbolo)) {
                avancar();
                lido.tipo = simbolo;
                lido.literal = literal();
                return lido;
            }
        }
        if (eh(".") && atual(1).tipo == "atomo" && atual(1).colado) {
            avancar();
            lido.tipo = "interna";
            lido.nome = "." + avancar().texto;
            if (ACOES_INTERNAS.count(lido.nome) == 0) {
                throw erro("acao interna desconhecida " + lido.nome +
                           " (aceitas: .abolish, .broadcast, .drop_intention, .fail, .my_name, .print, .send)", token);
            }
            if (eh("(")) {
                lido.argumentos = argumentos();
            }
            return lido;
        }
        if (token.tipo == "var") {
            avancar();
            esperar("=", "esperava '=' depois da variavel");
            lido.tipo = "=";
            lido.literal = novo(No::VARIAVEL, token.texto);
            lido.expressao = expressao();
            return lido;
        }
        if (eh("true")) {
            avancar();
            return lido;                                // tipo vazio: não vira passo
        }
        lido.tipo = "acao";
        lido.literal = literal();
        return lido;
    }

private:
    std::vector<Token> tokens_;
    size_t posicao_ = 0;
    std::string arquivo_;
    std::string fonte_;
};

// =============================================================================================
// 3. AVALIAR: contas e contexto (com as crenças do agente, as regras e o ambiente)
// =============================================================================================
// Uma conta usou uma variável que ainda não tem valor.
struct NaoLigada {
    std::string nome;
};

Termo chamar_funcao(const std::string& nome, const std::vector<double>& x) {
    auto precisa = [&](size_t quantos) {
        if (x.size() != quantos) {
            throw ErroASL(nome + " precisa de " + std::to_string(quantos) + " argumento(s)");
        }
    };
    if (nome == "math.abs") { precisa(1); return std::fabs(x[0]); }
    if (nome == "math.min") { precisa(2); return std::min(x[0], x[1]); }
    if (nome == "math.max") { precisa(2); return std::max(x[0], x[1]); }
    if (nome == "math.sqrt") { precisa(1); return std::sqrt(x[0]); }
    if (nome == "math.floor") { precisa(1); return std::floor(x[0]); }
    if (nome == "math.ceil") { precisa(1); return std::ceil(x[0]); }
    if (nome == "math.round") { precisa(1); return std::floor(x[0] + 0.5); }
    throw ErroASL("funcao desconhecida " + nome +
                  " (aceitas: math.abs, math.min, math.max, math.sqrt, math.floor, math.ceil, math.round)");
}

// Valor de uma expressão: número, texto ou nome (átomo).
Termo avaliar(const No& expressao, const Ligacoes& ligacoes) {
    switch (expressao.tipo) {
        case No::NUMERO:
            return expressao.numero;
        case No::TEXTO:
            return expressao.texto;
        case No::VARIAVEL: {
            auto achado = ligacoes.find(expressao.texto);
            if (achado == ligacoes.end()) {
                throw NaoLigada{expressao.texto};
            }
            return achado->second;
        }
        case No::LITERAL:
            if (!expressao.filhos.empty()) {
                throw ErroASL("linha " + std::to_string(expressao.linha) + ": " + expressao.texto +
                              "(...) nao e um valor");
            }
            return expressao.texto;
        case No::FUNCAO: {
            std::vector<double> valores;
            for (const NoPtr& argumento : expressao.filhos) {
                valores.push_back(avaliar(*argumento, ligacoes).numero);
            }
            return chamar_funcao(expressao.texto, valores);
        }
        default:
            break;
    }
    Termo a = avaliar(*expressao.filhos[0], ligacoes);
    Termo b = avaliar(*expressao.filhos[1], ligacoes);
    if (!a.eh_numero || !b.eh_numero) {
        throw ErroASL("conta com algo que nao e numero: " + a.para_texto() + " " + expressao.texto + " " +
                      b.para_texto());
    }
    const std::string& operador = expressao.texto;
    if (operador == "+") return a.numero + b.numero;
    if (operador == "-") return a.numero - b.numero;
    if (operador == "*") return a.numero * b.numero;
    if (operador == "/") return a.numero / b.numero;
    if (operador == "div") return std::floor(a.numero / b.numero);
    return a.numero - b.numero * std::floor(a.numero / b.numero);    // mod
}

// Argumento de um literal para a biblioteca: variável livre fica como nome ("C").
Termo para_termo(const No& expressao, const Ligacoes& ligacoes) {
    if (expressao.tipo == No::VARIAVEL) {
        auto achado = ligacoes.find(expressao.texto);
        return achado != ligacoes.end() ? achado->second : Termo(expressao.texto);
    }
    return avaliar(expressao, ligacoes);
}

bool comparar(const std::string& operador, const Termo& a, const Termo& b) {
    if (operador == "==") return termos_iguais(a, b);
    if (operador == "\\==") return !termos_iguais(a, b);
    if (a.eh_numero != b.eh_numero) return false;
    if (a.eh_numero) {
        if (operador == "<") return a.numero < b.numero;
        if (operador == "<=") return a.numero <= b.numero;
        if (operador == ">") return a.numero > b.numero;
        return a.numero >= b.numero;
    }
    if (operador == "<") return a.texto < b.texto;
    if (operador == "<=") return a.texto <= b.texto;
    if (operador == ">") return a.texto > b.texto;
    return a.texto >= b.texto;
}

Ligacoes com(Ligacoes ligacoes, const std::string& nome, const Termo& valor) {
    ligacoes.insert_or_assign(nome, valor);
    return ligacoes;
}

// Acha as respostas de um contexto: cada resposta é um conjunto de ligações.
std::vector<Ligacoes> respostas(Agente& agente, const No& no, const Ligacoes& ligacoes);

std::vector<Ligacoes> comparacao(const No& no, const Ligacoes& ligacoes) {
    std::string operador = no.texto;
    if (operador == "=") {
        const No* lados[2][2] = {{no.filhos[0].get(), no.filhos[1].get()},
                                 {no.filhos[1].get(), no.filhos[0].get()}};
        for (auto& par : lados) {
            const No& livre = *par[0];
            if (livre.tipo == No::VARIAVEL && ligacoes.count(livre.texto) == 0) {
                try {
                    return {com(ligacoes, livre.texto, avaliar(*par[1], ligacoes))};
                } catch (const NaoLigada&) {
                    return {};
                }
            }
        }
        operador = "==";
    }
    try {
        Termo a = avaliar(*no.filhos[0], ligacoes);
        Termo b = avaliar(*no.filhos[1], ligacoes);
        if (comparar(operador, a, b)) {
            return {ligacoes};
        }
    } catch (const NaoLigada&) {
    }
    return {};
}

// cabeca :- corpo. As variáveis da regra vivem só dentro dela.
std::vector<Ligacoes> chamar_regra(Agente& agente, const Regra& regra, const Crenca& pergunta,
                                   const Ligacoes& ligacoes) {
    Ligacoes escopo;
    std::vector<std::pair<std::string, std::string>> devolver;   // (variável da regra, variável livre)
    std::vector<std::pair<std::string, Termo>> fixar;            // (variável livre, valor da cabeça)
    for (size_t i = 0; i < pergunta.argumentos.size(); i++) {
        const No& cabeca = *regra.cabeca->filhos[i];
        const Termo& termo = pergunta.argumentos[i];
        bool livre = termo.eh_variavel();
        if (cabeca.tipo == No::VARIAVEL) {
            auto achado = escopo.find(cabeca.texto);
            if (livre) {
                devolver.push_back({cabeca.texto, termo.texto});
            } else if (achado != escopo.end() && !termos_iguais(achado->second, termo)) {
                return {};
            } else {
                escopo.insert_or_assign(cabeca.texto, termo);
            }
        } else {
            Termo valor = avaliar(cabeca, {});
            if (livre) {
                fixar.push_back({termo.texto, valor});
            } else if (!termos_iguais(valor, termo)) {
                return {};
            }
        }
    }
    std::vector<Ligacoes> resultado;
    for (const Ligacoes& resposta : respostas(agente, *regra.corpo, escopo)) {
        Ligacoes novas = ligacoes;
        std::vector<std::pair<std::string, Termo>> pares;
        for (const auto& [da_regra, da_pergunta] : devolver) {
            auto achado = resposta.find(da_regra);
            if (achado != resposta.end()) {
                pares.push_back({da_pergunta, achado->second});
            }
        }
        pares.insert(pares.end(), fixar.begin(), fixar.end());
        bool encaixa = true;
        for (const auto& [variavel, valor] : pares) {
            if (variavel == "_") {
                continue;
            }
            auto achado = novas.find(variavel);
            if (achado == novas.end()) {
                novas.insert({variavel, valor});
            } else if (!termos_iguais(achado->second, valor)) {
                encaixa = false;
            }
        }
        if (encaixa) {
            resultado.push_back(novas);
        }
    }
    return resultado;
}

std::vector<Ligacoes> literal_do_contexto(Agente& agente, const No& no, const Ligacoes& ligacoes) {
    std::vector<Termo> argumentos;
    try {
        for (const NoPtr& argumento : no.filhos) {
            argumentos.push_back(para_termo(*argumento, ligacoes));
        }
    } catch (const NaoLigada&) {
        return {};
    }
    Crenca padrao(no.texto, argumentos);
    std::vector<Ligacoes> resultado;
    // (1) crenças
    for (const Crenca& crenca : agente.crencas.todas()) {
        std::optional<Ligacoes> resposta = unificar(padrao, crenca, ligacoes);
        if (resposta && no.fonte) {
            Termo fonte = para_termo(*no.fonte, *resposta);
            resposta = unificar(Crenca("f", {fonte}), Crenca("f", {crenca.fonte}), *resposta);
        }
        if (resposta) {
            resultado.push_back(*resposta);
        }
    }
    // (2) regras
    for (const auto& regra : agente.regras) {
        if (regra->cabeca->texto == no.texto && regra->cabeca->filhos.size() == no.filhos.size()) {
            for (const Ligacoes& resposta : chamar_regra(agente, *regra, padrao, ligacoes)) {
                resultado.push_back(resposta);
            }
        }
    }
    // (3) condição do ambiente (um método registrado com esse nome)
    if (agente.ambiente != nullptr && agente.ambiente->tem_metodo(no.texto)) {
        bool tudo_ligado = true;
        for (const Termo& termo : argumentos) {
            if (termo.eh_variavel()) {
                tudo_ligado = false;
            }
        }
        if (tudo_ligado) {
            std::optional<bool> vale = agente.ambiente->avaliar_condicao(agente, no.texto, argumentos);
            if (vale && *vale) {
                resultado.push_back(ligacoes);
            }
        }
    }
    return resultado;
}

std::vector<Ligacoes> respostas(Agente& agente, const No& no, const Ligacoes& ligacoes) {
    switch (no.tipo) {
        case No::E: {
            std::vector<Ligacoes> resultado;
            for (const Ligacoes& parcial : respostas(agente, *no.filhos[0], ligacoes)) {
                for (const Ligacoes& completa : respostas(agente, *no.filhos[1], parcial)) {
                    resultado.push_back(completa);
                }
            }
            return resultado;
        }
        case No::OU: {
            std::vector<Ligacoes> resultado = respostas(agente, *no.filhos[0], ligacoes);
            for (const Ligacoes& outra : respostas(agente, *no.filhos[1], ligacoes)) {
                resultado.push_back(outra);
            }
            return resultado;
        }
        case No::NAO:
            if (respostas(agente, *no.filhos[0], ligacoes).empty()) {
                return {ligacoes};
            }
            return {};
        case No::CONSTANTE:
            if (no.valor) {
                return {ligacoes};
            }
            return {};
        case No::COMPARACAO:
            return comparacao(no, ligacoes);
        default:
            return literal_do_contexto(agente, no, ligacoes);
    }
}

// =============================================================================================
// 4. INSTALAR: árvore -> crenças, Planos e objetivos de um Agente
// =============================================================================================
bool eh_simples(const No& no) {
    return no.tipo == No::NUMERO || no.tipo == No::TEXTO || no.tipo == No::VARIAVEL ||
           (no.tipo == No::LITERAL && no.filhos.empty());
}

// Para o .print: textos sem aspas, números como 20 (não 20.0), literais como b(1, 2).
std::string texto_de(const No& expressao, const Ligacoes& ligacoes) {
    if (expressao.tipo == No::LITERAL && !expressao.filhos.empty()) {
        std::string texto = expressao.texto + "(";
        for (size_t i = 0; i < expressao.filhos.size(); i++) {
            texto += (i > 0 ? ", " : "") + texto_de(*expressao.filhos[i], ligacoes);
        }
        return texto + ")";
    }
    return avaliar(expressao, ligacoes).para_texto();
}

// X = expressão (ou .my_name(X)): liga X ao valor; se X já tem valor, confere se é igual.
Passo passo_de_conta(NoPtr variavel, NoPtr expressao, bool nome_do_agente = false) {
    return interno(nome_do_agente ? ".my_name" : "=",
                   [variavel, expressao, nome_do_agente](Agente& agente, const Ligacoes& ligacoes)
                       -> std::optional<Ligacoes> {
        Termo valor(0);
        try {
            valor = nome_do_agente ? Termo(agente.nome) : avaliar(*expressao, ligacoes);
        } catch (const NaoLigada&) {
            return std::nullopt;
        }
        if (variavel->tipo != No::VARIAVEL) {
            if (termos_iguais(avaliar(*variavel, ligacoes), valor)) {
                return ligacoes;
            }
            return std::nullopt;
        }
        auto achado = ligacoes.find(variavel->texto);
        if (achado != ligacoes.end()) {
            if (termos_iguais(achado->second, valor)) {
                return ligacoes;
            }
            return std::nullopt;
        }
        return com(ligacoes, variavel->texto, valor);
    });
}

class Montador {
public:
    explicit Montador(const std::string& arquivo) : arquivo_(arquivo) {}

    Crenca fato(const No& literal) const {
        std::vector<Termo> argumentos;
        try {
            for (const NoPtr& argumento : literal.filhos) {
                argumentos.push_back(avaliar(*argumento, {}));
            }
        } catch (const NaoLigada& erro) {
            throw ErroASL(arquivo_ + ":" + std::to_string(literal.linha) +
                          ": crenca e objetivo iniciais nao podem ter variavel (" + erro.nome + ")");
        }
        return Crenca(literal.texto, argumentos);
    }

    Termo termo_simples(const No& expressao, int linha) const {
        if (expressao.tipo == No::VARIAVEL) {
            return Termo(expressao.texto);
        }
        try {
            return avaliar(expressao, {});
        } catch (const NaoLigada&) {
            throw ErroASL(arquivo_ + ":" + std::to_string(linha) +
                          ": no gatilho, use so nomes, numeros e variaveis");
        }
    }

    Plano montar_plano(const PlanoLido& lido) {
        std::vector<Termo> argumentos;
        for (const NoPtr& argumento : lido.gatilho->filhos) {
            argumentos.push_back(termo_simples(*argumento, lido.linha));
        }
        std::optional<Termo> fonte;
        if (lido.gatilho->fonte) {
            fonte = termo_simples(*lido.gatilho->fonte, lido.linha);
        }
        contador_ = 0;
        std::vector<Passo> corpo;
        for (const PassoLido& passo : lido.corpo) {
            for (const Passo& montado : montar_passo(passo)) {
                corpo.push_back(montado);
            }
        }
        Plano plano(lido.tipo, Crenca(lido.gatilho->texto, argumentos), sempre, corpo, fonte);
        if (lido.contexto) {
            NoPtr arvore = lido.contexto;
            plano.contexto_do_agente = [arvore](Agente& agente, const Ligacoes& ligacoes)
                -> std::optional<Ligacoes> {
                std::vector<Ligacoes> todas = respostas(agente, *arvore, ligacoes);
                if (todas.empty()) {
                    return std::nullopt;
                }
                return todas[0];
            };
        }
        plano.texto_original = lido.texto;
        plano.rotulo = lido.rotulo;
        return plano;
    }

private:
    std::string arquivo_;
    int contador_ = 0;

    // Argumentos simples vão direto; uma conta (B - 20) vira uma variável _E1 calculada antes.
    std::vector<Termo> argumentos_da_biblioteca(const No& literal, std::vector<Passo>& antes) {
        std::vector<Termo> termos;
        for (const NoPtr& argumento : literal.filhos) {
            if (eh_simples(*argumento)) {
                termos.push_back(argumento->tipo == No::VARIAVEL ? Termo(argumento->texto)
                                                                 : para_termo(*argumento, {}));
            } else {
                contador_++;
                std::string nome = "_E" + std::to_string(contador_);
                antes.push_back(passo_de_conta(novo(No::VARIAVEL, nome), argumento));
                termos.push_back(Termo(nome));
            }
        }
        return termos;
    }

    std::vector<Passo> montar_passo(const PassoLido& passo) {
        if (passo.tipo == "=") {
            return {passo_de_conta(passo.literal, passo.expressao)};
        }
        if (passo.tipo == "interna") {
            return montar_interna(passo);
        }
        std::vector<Passo> passos;
        std::vector<Termo> termos = argumentos_da_biblioteca(*passo.literal, passos);
        const std::string& nome = passo.literal->texto;
        if (passo.tipo == "acao") {
            passos.push_back(Passo("fazer", Crenca(nome, termos)));
        } else if (passo.tipo == "+" || passo.tipo == "-" || passo.tipo == "!") {
            passos.push_back(Passo(passo.tipo, Crenca(nome, termos)));
        } else if (passo.tipo == "-+") {
            passos.push_back(Passo("-", Crenca(nome, std::vector<Termo>(termos.size(), Termo("_")))));
            passos.push_back(Passo("+", Crenca(nome, termos)));
        } else if (passo.tipo == "!!") {
            Crenca modelo(nome, termos);
            passos.push_back(interno("!!" + nome, [modelo](Agente& agente, const Ligacoes& ligacoes)
                                                      -> std::optional<Ligacoes> {
                agente.adicionar_objetivo(substituir(modelo, ligacoes));
                return ligacoes;
            }));
        } else {  // "?": consulta (crenças, regras e condições), liga as variáveis ou falha
            NoPtr literal = passo.literal;
            passos.push_back(interno("?" + nome, [literal](Agente& agente, const Ligacoes& ligacoes)
                                                     -> std::optional<Ligacoes> {
                std::vector<Ligacoes> todas = respostas(agente, *literal, ligacoes);
                if (todas.empty()) {
                    return std::nullopt;
                }
                return todas[0];
            }));
        }
        return passos;
    }

    std::vector<Passo> montar_interna(const PassoLido& passo) {
        const std::string& nome = passo.nome;
        std::vector<NoPtr> argumentos = passo.argumentos;
        auto precisa = [&](size_t quantos) {
            if (argumentos.size() != quantos) {
                throw ErroASL(arquivo_ + ":" + std::to_string(passo.linha) + ": " + nome + " precisa de " +
                              std::to_string(quantos) + " argumento(s)");
            }
        };
        if (nome == ".print") {
            return {interno(".print", [argumentos](Agente& agente, const Ligacoes& ligacoes)
                                          -> std::optional<Ligacoes> {
                std::string texto;
                for (const NoPtr& argumento : argumentos) {
                    try {
                        texto += texto_de(*argumento, ligacoes);
                    } catch (const NaoLigada& erro) {
                        texto += erro.nome;
                    }
                }
                std::cout << "[" << agente.nome << "] " << texto << "\n";
                return ligacoes;
            })};
        }
        if (nome == ".fail") {
            return {interno(".fail", [](Agente&, const Ligacoes&) -> std::optional<Ligacoes> {
                return std::nullopt;
            })};
        }
        if (nome == ".my_name") {
            precisa(1);
            return {passo_de_conta(argumentos[0], nullptr, true)};
        }
        std::vector<Passo> passos;
        if (nome == ".drop_intention") {
            precisa(1);
            std::vector<Termo> termos = argumentos_da_biblioteca(*argumentos[0], passos);
            passos.push_back(Passo("desistir", Crenca(argumentos[0]->texto, termos)));
            return passos;
        }
        if (nome == ".abolish") {
            precisa(1);
            std::vector<Termo> termos = argumentos_da_biblioteca(*argumentos[0], passos);
            passos.push_back(Passo("esquecer_todas", Crenca(argumentos[0]->texto, termos)));
            return passos;
        }
        NoPtr destino;
        if (nome == ".broadcast") {
            precisa(2);
            argumentos.insert(argumentos.begin(), nullptr);
        } else {  // .send
            precisa(3);
            destino = argumentos[0];
        }
        const No& performativa = *argumentos[1];
        const No& conteudo = *argumentos[2];
        if (performativa.tipo != No::LITERAL ||
            (performativa.texto != "tell" && performativa.texto != "untell" && performativa.texto != "achieve")) {
            throw ErroASL(arquivo_ + ":" + std::to_string(passo.linha) + ": " + nome +
                          " aceita tell, untell ou achieve");
        }
        if (conteudo.tipo != No::LITERAL) {
            throw ErroASL(arquivo_ + ":" + std::to_string(passo.linha) + ": o conteudo de " + nome +
                          " tem que ser um literal");
        }
        Crenca modelo(conteudo.texto, argumentos_da_biblioteca(conteudo, passos));
        std::string tipo_de_envio = performativa.texto;
        passos.push_back(interno(nome, [destino, modelo, tipo_de_envio](Agente& agente, const Ligacoes& ligacoes)
                                           -> std::optional<Ligacoes> {
            Crenca mensagem = substituir(modelo, ligacoes);
            std::vector<std::string> destinos;
            if (!destino) {                             // .broadcast: todos os outros
                if (agente.ambiente != nullptr) {
                    for (Agente* outro : agente.ambiente->agentes) {
                        if (outro != &agente) {
                            destinos.push_back(outro->nome);
                        }
                    }
                }
            } else {
                try {
                    destinos.push_back(avaliar(*destino, ligacoes).para_texto());
                } catch (const NaoLigada&) {
                    return std::nullopt;
                }
            }
            for (const std::string& nome_destino : destinos) {
                if (!enviar_mensagem(agente, nome_destino, tipo_de_envio, mensagem)) {
                    return std::nullopt;
                }
            }
            return ligacoes;
        }));
        return passos;
    }
};

}  // namespace

// =============================================================================================
// Programa e entradas
// =============================================================================================
void Programa::instalar(Agente& agente) const {
    for (const auto& regra : regras) {
        agente.regras.push_back(regra);
    }
    Montador montador(arquivo);
    for (const NoPtr& literal : crencas) {
        agente.adicionar_crenca(montador.fato(*literal));
    }
    for (const PlanoLido& lido : planos) {
        agente.adicionar_plano(montador.montar_plano(lido));
        for (const PassoLido& passo : lido.corpo) {
            if (passo.tipo == "acao") {
                agente.acoes_usadas.push_back(AcaoUsada{passo.literal->texto, passo.literal->filhos.size(),
                                                        arquivo + ":" + std::to_string(passo.literal->linha)});
            }
        }
    }
    if (agente.ambiente != nullptr) {
        agente.ambiente->verificar_acoes(agente);
    }
    for (const NoPtr& literal : objetivos) {
        agente.adicionar_objetivo(montador.fato(*literal));
    }
}

Programa ler_texto(const std::string& texto, const std::string& arquivo) {
    return Parser(separar_tokens(texto, arquivo), arquivo, texto).programa();
}

Programa ler_arquivo(const std::string& caminho) {
    std::ifstream entrada(caminho, std::ios::binary);
    if (!entrada) {
        throw ErroASL("nao consegui abrir " + caminho);
    }
    std::ostringstream conteudo;
    conteudo << entrada.rdbuf();
    return ler_texto(conteudo.str(), caminho);
}

Agente ler_asl(const std::string& caminho, const std::string& nome, bool rastro) {
    std::string nome_do_agente = nome;
    if (nome_do_agente.empty()) {
        size_t barra = caminho.find_last_of("/\\");
        nome_do_agente = caminho.substr(barra == std::string::npos ? 0 : barra + 1);
        size_t ponto = nome_do_agente.rfind('.');
        if (ponto != std::string::npos) {
            nome_do_agente = nome_do_agente.substr(0, ponto);
        }
    }
    Agente agente(nome_do_agente);
    agente.mostrar_rastro = rastro;
    ler_arquivo(caminho).instalar(agente);
    return agente;
}

Crenca ler_literal(const std::string& texto) {
    Parser parser(separar_tokens(texto, "<texto>"), "<texto>", texto);
    NoPtr literal = parser.literal();
    if (!parser.no_fim()) {
        throw parser.erro("depois do literal nao pode ter mais nada");
    }
    std::vector<Termo> argumentos;
    for (const NoPtr& argumento : literal->filhos) {
        argumentos.push_back(para_termo(*argumento, {}));
    }
    std::string fonte = "eu";
    if (literal->fonte) {
        fonte = para_termo(*literal->fonte, {}).para_texto();
    }
    return Crenca(literal->texto, argumentos, fonte);
}

std::vector<Ligacoes> consultar(Agente& agente, const std::string& pergunta) {
    Parser parser(separar_tokens(pergunta, "<consulta>"), "<consulta>", pergunta);
    NoPtr arvore = parser.contexto();
    if (!parser.no_fim()) {
        throw parser.erro("a pergunta terminou antes do fim");
    }
    std::vector<Ligacoes> resultado;
    for (const Ligacoes& resposta : respostas(agente, *arvore, {})) {
        Ligacoes limpa;
        for (const auto& [nome, valor] : resposta) {
            if (nome.empty() || nome[0] != '_') {
                limpa.insert({nome, valor});
            }
        }
        resultado.push_back(limpa);
    }
    return resultado;
}

bool enviar_mensagem(Agente& remetente, const std::string& destino, const std::string& tipo,
                     const Crenca& mensagem) {
    if (tipo == "tell") {
        return remetente.contar(destino, mensagem);
    }
    Agente* outro = remetente.ambiente != nullptr ? remetente.ambiente->buscar_agente(destino) : nullptr;
    if (outro == nullptr) {
        return false;
    }
    if (tipo == "untell") {
        outro->anotar("esqueceu " + mensagem.texto() + " a pedido de " + remetente.nome);
        outro->remover_crenca(mensagem);
    } else {
        outro->anotar("recebeu o pedido !" + mensagem.texto() + " de " + remetente.nome);
        outro->adicionar_objetivo(Crenca(mensagem.predicado, mensagem.argumentos, remetente.nome));
    }
    return true;
}

}  // namespace asl
}  // namespace bdi
