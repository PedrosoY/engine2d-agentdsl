#include "bdi/agente.hpp"

#include <algorithm>
#include <cctype>
#include <fstream>
#include <iostream>
#include <sstream>

#include "bdi/ambiente.hpp"
#include "bdi/asl.hpp"

namespace bdi {

// ----- olhar dentro do agente --------------------------------------------------------

std::vector<Crenca> Agente::listar_crencas() const {
    return crencas.todas();
}

std::vector<Crenca> Agente::listar_objetivos() const {
    std::vector<Crenca> objetivos;
    for (const Intencao& intencao : intencoes) {
        for (const Quadro& quadro : intencao.quadros) {
            if (quadro.evento.tipo == NOVO_OBJETIVO) {
                objetivos.push_back(quadro.evento.literal);
            }
        }
    }
    for (const Evento& evento : eventos) {
        if (evento.tipo == NOVO_OBJETIVO) {
            objetivos.push_back(evento.literal);
        }
    }
    return objetivos;
}

std::vector<std::string> Agente::listar_planos() const {
    std::vector<std::string> textos;
    for (const Plano& plano : planos) {
        textos.push_back(plano.texto());
    }
    return textos;
}

std::optional<Termo> Agente::valor(const std::string& predicado, size_t posicao) const {
    for (const Crenca& crenca : crencas.todas()) {
        if (crenca.predicado == predicado && posicao < crenca.argumentos.size()) {
            return crenca.argumentos[posicao];
        }
    }
    return std::nullopt;
}

std::vector<Ligacoes> Agente::consultar(const std::string& pergunta) {
    return asl::consultar(*this, pergunta);
}

bool Agente::acredita(const std::string& pergunta) {
    return !consultar(pergunta).empty();
}

// ----- mudar o agente pelo programa (texto em AgentSpeak) ---------------------------

bool Agente::crer(const std::string& crenca) {
    return adicionar_crenca(asl::ler_literal(crenca));
}

int Agente::esquecer_todas(const std::string& crenca) {
    Crenca padrao = asl::ler_literal(crenca);
    int quantas = 0;
    while (remover_crenca(padrao)) {
        quantas++;
    }
    return quantas;
}

bool Agente::esquecer(const std::string& crenca) {
    return remover_crenca(asl::ler_literal(crenca));
}

void Agente::dar_objetivo(const std::string& objetivo) {
    adicionar_objetivo(asl::ler_literal(objetivo));
}

bool Agente::contar(const std::string& destino, const std::string& crenca) {
    return contar(destino, asl::ler_literal(crenca));
}

bool Agente::pedir(const std::string& destino, const std::string& objetivo) {
    return asl::enviar_mensagem(*this, destino, "achieve", asl::ler_literal(objetivo));
}

// ----- montar o agente --------------------------------------------------------------

Agente& Agente::adicionar_plano(const Plano& plano) {
    planos.push_back(plano);
    planos.back().numero = static_cast<int>(planos.size());
    return *this;
}

// ----- montar o agente pelo código ---------------------------------------------------

Agente& Agente::adicionar_asl(const std::string& texto) {
    asl::ler_texto(texto, "<" + nome + ">").instalar(*this);
    return *this;
}

// Lê o texto e confere que ele tem uma coisa só, do tipo pedido (um plano ou uma regra).
static void adicionar_um(Agente& agente, const std::string& o_que, const std::string& texto) {
    asl::Programa programa = asl::ler_texto(texto, "<" + agente.nome + ">");
    size_t planos = programa.planos.size();
    size_t regras = programa.regras.size();
    size_t outros = programa.crencas.size() + programa.objetivos.size() + (o_que == "plano" ? regras : planos);
    if ((o_que == "plano" ? planos : regras) != 1 || outros != 0) {
        std::string uma_linha;
        std::istringstream palavras(texto);
        std::string palavra;
        while (palavras >> palavra) {
            uma_linha += (uma_linha.empty() ? "" : " ") + palavra;
        }
        throw asl::ErroASL("adicionar_" + o_que + " recebe " + (o_que == "regra" ? "uma " : "um ") + o_que +
                           " so; para mais coisas, use adicionar_asl: " + uma_linha);
    }
    programa.instalar(agente);
}

Agente& Agente::adicionar_plano(const std::string& plano) {
    adicionar_um(*this, "plano", plano);
    return *this;
}

// '+!limpar( C )' -> '+!limpar(C)': para comparar textos sem ligar para os espaços.
static std::string sem_espacos(const std::string& texto) {
    std::string saida;
    for (char c : texto) {
        if (!std::isspace(static_cast<unsigned char>(c))) {
            saida += c;
        }
    }
    return saida;
}

static std::string sem_ponto_final(std::string texto) {
    if (!texto.empty() && texto.back() == '.') {
        texto.pop_back();
    }
    return texto;
}

static void renumerar(std::vector<Plano>& planos) {
    for (size_t i = 0; i < planos.size(); i++) {
        planos[i].numero = static_cast<int>(i + 1);
    }
}

int Agente::remover_plano(int numero) {
    if (numero < 1 || numero > static_cast<int>(planos.size())) {
        return 0;
    }
    planos.erase(planos.begin() + (numero - 1));
    renumerar(planos);
    return 1;
}

int Agente::remover_plano(const std::string& qual) {
    std::string procurado = sem_ponto_final(sem_espacos(qual));
    if (!procurado.empty() && procurado[0] == '@') {
        procurado.erase(0, 1);
    }
    size_t antes = planos.size();
    planos.erase(std::remove_if(planos.begin(), planos.end(), [&](const Plano& plano) {
                     return (!plano.rotulo.empty() && procurado == plano.rotulo) ||
                            procurado == sem_espacos(plano.gatilho.texto()) ||
                            procurado == sem_ponto_final(sem_espacos(plano.texto()));
                 }),
                 planos.end());
    renumerar(planos);
    return static_cast<int>(antes - planos.size());
}

int Agente::remover_regra(const std::string& qual) {
    std::string procurado = sem_ponto_final(sem_espacos(qual));
    size_t antes = regras.size();
    regras.erase(std::remove_if(regras.begin(), regras.end(), [&](const std::shared_ptr<const asl::Regra>& regra) {
                     std::string inteira = sem_ponto_final(sem_espacos(regra->texto));
                     return procurado == regra->cabeca->texto ||
                            procurado == inteira.substr(0, inteira.find(":-")) || procurado == inteira;
                 }),
                 regras.end());
    return static_cast<int>(antes - regras.size());
}

Agente& Agente::adicionar_regra(const std::string& regra) {
    adicionar_um(*this, "regra", regra);
    return *this;
}

std::string Agente::para_asl() const {
    std::vector<std::vector<std::string>> grupos(4);    // crenças, regras, objetivos, planos
    for (const Crenca& crenca : crencas.todas()) {
        if (crenca.fonte == "eu") {
            grupos[0].push_back(crenca.texto() + ".");
        }
    }
    for (const auto& regra : regras) {
        grupos[1].push_back(regra->texto);
    }
    for (const Crenca& objetivo : listar_objetivos()) {
        grupos[2].push_back("!" + objetivo.texto() + ".");
    }
    for (const Plano& plano : planos) {
        grupos[3].push_back(plano.texto_original.empty()
                                ? "// montado em C++, sem texto AgentSpeak: " + plano.texto()
                                : plano.texto_original);
    }
    std::string texto = "// agente " + nome + " (gerado por salvar_asl)\n";
    for (const auto& grupo : grupos) {
        if (!grupo.empty()) {
            texto += "\n";
            for (const std::string& linha : grupo) {
                texto += linha + "\n";
            }
        }
    }
    return texto;
}

void Agente::salvar_asl(const std::string& caminho) const {
    std::ofstream saida(caminho, std::ios::binary);
    if (!saida) {
        throw asl::ErroASL("nao consegui gravar " + caminho);
    }
    saida << para_asl();
}

bool Agente::adicionar_crenca(const Crenca& crenca) {
    if (!crencas.adicionar(crenca)) {
        return false;
    }
    eventos.push_back(Evento(ADICIONOU_CRENCA, crenca));
    return true;
}

bool Agente::remover_crenca(const Crenca& padrao) {
    std::optional<Crenca> removida = crencas.remover(padrao);
    if (!removida) {
        return false;
    }
    eventos.push_back(Evento(REMOVEU_CRENCA, *removida));
    return true;
}

void Agente::adicionar_objetivo(const Crenca& objetivo) {
    eventos.push_back(Evento(NOVO_OBJETIVO, objetivo));
}

// Larga todas as intenções que estão tentando alcançar o objetivo (.drop_intention do Jason).
// Aceita variáveis: desistir(Crenca("ir_para", {"_"})) larga qualquer ir_para.
int Agente::desistir(const Crenca& objetivo) {
    std::vector<Intencao> ficam;
    for (const Intencao& intencao : intencoes) {
        if (!persegue(intencao, objetivo)) {
            ficam.push_back(intencao);
        }
    }
    int largadas = static_cast<int>(intencoes.size() - ficam.size());
    intencoes = ficam;
    return largadas;
}

// ----- comunicação ------------------------------------------------------------------

bool Agente::contar(const std::string& destino, const Crenca& crenca) {
    if (ambiente == nullptr) {
        return false;
    }
    return ambiente->entregar(*this, destino, crenca);
}

void Agente::receber(const Crenca& crenca, const std::string& remetente) {
    anotar("recebeu " + crenca.texto() + " de " + remetente);
    adicionar_crenca(Crenca(crenca.predicado, crenca.argumentos, remetente));
}

// ----- percepção --------------------------------------------------------------------

void Agente::atualizar_percepcoes(const std::vector<Crenca>& percepcoes) {
    // o que não é mais percebido sai da base...
    for (const Crenca& crenca : crencas.todas()) {
        if (crenca.fonte != "percepcao") {
            continue;
        }
        bool ainda_percebida = false;
        for (const Crenca& p : percepcoes) {
            if (crenca.mesma_que(p)) {
                ainda_percebida = true;
            }
        }
        if (!ainda_percebida) {
            remover_crenca(crenca);
        }
    }
    // ...e o que é novo entra (cada mudança gera um evento)
    for (const Crenca& p : percepcoes) {
        adicionar_crenca(Crenca(p.predicado, p.argumentos, "percepcao"));
    }
}

// ----- o ciclo ----------------------------------------------------------------------

void Agente::ciclo() {
    if (ambiente != nullptr) {
        atualizar_percepcoes(ambiente->perceber(*this));
    }
    tratar_eventos();
    executar_intencoes();
}

bool Agente::ocupado() const {
    return !eventos.empty() || !intencoes.empty();
}

std::vector<Opcao> Agente::planos_aplicaveis(const Evento& evento) const {
    std::vector<Opcao> opcoes;
    for (const Plano& plano : planos) {
        if (plano.gatilho.tipo != evento.tipo) {
            continue;
        }
        std::optional<Ligacoes> ligacoes = unificar(plano.gatilho.literal, evento.literal, {});
        if (ligacoes && plano.fonte) {
            // +b[source(F)]: a fonte também tem que encaixar (F pode ser variável)
            ligacoes = unificar(Crenca("fonte", {*plano.fonte}), Crenca("fonte", {evento.literal.fonte}),
                                *ligacoes);
        }
        if (!ligacoes) {
            continue;
        }
        if (plano.contexto_do_agente) {
            // contexto lido de um .asl: precisa do agente (regras e condições do ambiente)
            ligacoes = plano.contexto_do_agente(const_cast<Agente&>(*this), *ligacoes);
        } else {
            ligacoes = plano.contexto(crencas, *ligacoes);
        }
        if (ligacoes) {
            opcoes.push_back(Opcao{plano, *ligacoes});
        }
    }
    return opcoes;
}

std::optional<Opcao> Agente::primeiro_aplicavel(const Evento& evento) const {
    std::vector<Opcao> opcoes = planos_aplicaveis(evento);
    if (opcoes.empty()) {
        return std::nullopt;
    }
    return opcoes[0];
}

// ----- passo 2: tratar os eventos -------------------------------------------------

// Trata os eventos que estão na fila agora; os que nascerem depois ficam para o próximo ciclo.
void Agente::tratar_eventos() {
    size_t quantos = eventos.size();
    for (size_t i = 0; i < quantos; i++) {
        Evento evento = eventos.front();
        eventos.pop_front();
        Intencao intencao;
        ultimo_id_++;
        intencao.id = ultimo_id_;
        empilhar_plano(intencao, evento);
        if (!intencao.quadros.empty()) {
            intencoes.push_back(intencao);
        }
    }
}

// Escolhe o primeiro plano aplicável e o põe em cima da intenção.
// Objetivo sem plano é uma falha (-!g); crença sem plano é só descartada.
void Agente::empilhar_plano(Intencao& intencao, const Evento& evento) {
    std::optional<Opcao> opcao = primeiro_aplicavel(evento);
    if (opcao) {
        anotar(evento.texto() + " -> plano " + std::to_string(opcao->plano.numero));
        intencao.quadros.push_back(Quadro(opcao->plano, opcao->ligacoes, evento));
    } else if (evento.tipo == NOVO_OBJETIVO) {
        anotar("sem plano para " + evento.texto());
        tratar_falha(intencao, evento.literal);
    }
}

// ----- passo 3: avançar as intenções até uma ação -----------------------------------

void Agente::executar_intencoes() {
    passos_neste_ciclo_ = 0;
    size_t vezes = intencoes.size();                    // cada intenção tem a vez uma vez por ciclo
    for (size_t i = 0; i < vezes; i++) {
        if (intencoes.empty()) {
            return;                                     // um desistir pode ter largado todas
        }
        Intencao intencao = intencoes.front();          // sai da frente da fila...
        intencoes.erase(intencoes.begin());
        bool agiu = avancar_ate_agir(intencao);
        if (!intencao.quadros.empty()) {
            intencoes.push_back(intencao);              // ...e volta no fim (round-robin)
        }
        if (agiu) {
            return;                                     // um corpo, uma ação por ciclo
        }
    }
}

// Executa passos desta intenção até uma ação no ambiente. true se agiu.
bool Agente::avancar_ate_agir(Intencao& intencao) {
    while (passos_neste_ciclo_ < MAXIMO_DE_PASSOS_POR_CICLO) {
        tirar_quadros_terminados(intencao);
        if (intencao.quadros.empty()) {
            return false;                               // a intenção acabou
        }
        passos_neste_ciclo_++;
        if (executar_passo(intencao)) {
            return true;
        }
    }
    return false;
}

void Agente::tirar_quadros_terminados(Intencao& intencao) {
    while (!intencao.quadros.empty() && intencao.quadros.back().terminou()) {
        intencao.quadros.pop_back();
    }
}

// Executa o próximo passo do plano do topo. Devolve true se foi uma ação no ambiente.
bool Agente::executar_passo(Intencao& intencao) {
    Quadro& quadro = intencao.quadros.back();
    Passo passo = quadro.plano.corpo[quadro.proximo];
    quadro.proximo++;
    if (passo.tipo == "interno") {
        executar_interno(intencao, passo);
        return false;                                   // não é ação no ambiente: não gasta o ciclo
    }
    Crenca literal = substituir(passo.literal, quadro.ligacoes);
    // (daqui para baixo não usamos mais "quadro": a pilha pode mudar)

    bool deu_certo = true;
    if (passo.tipo == "fazer") {
        deu_certo = ambiente != nullptr && ambiente->executar(*this, literal);
    } else if (passo.tipo == "+") {
        adicionar_crenca(literal);
    } else if (passo.tipo == "-") {
        remover_crenca(literal);                        // remover o que não existe não é erro
    } else if (passo.tipo == "!") {
        alcancar(intencao, literal);
    } else if (passo.tipo == "esquecer_todas") {
        while (remover_crenca(literal)) {
        }
    } else if (passo.tipo == "desistir") {
        desistir(literal);
        if (persegue(intencao, literal)) {
            intencao.quadros.clear();                   // desistiu do próprio objetivo
        }
        anotar("desistiu de " + literal.texto());
    } else {  // "contar"
        deu_certo = contar(passo.destino, literal);
    }

    if (!deu_certo) {
        anotar("a acao " + literal.texto() + " falhou");
        falhar_quadro_do_topo(intencao);
    }
    return passo.tipo == "fazer";
}

// Passo "interno": a função decide; as ligações que ela devolve valem dali em diante.
void Agente::executar_interno(Intencao& intencao, const Passo& passo) {
    std::optional<Ligacoes> ligacoes = passo.funcao(*this, intencao.quadros.back().ligacoes);
    if (!ligacoes) {
        anotar("a acao " + passo.literal.texto() + " falhou");
        falhar_quadro_do_topo(intencao);
    } else {
        intencao.quadros.back().ligacoes = *ligacoes;
    }
}

// !g: o plano de g vai para cima desta mesma intenção, já neste ciclo.
void Agente::alcancar(Intencao& intencao, const Crenca& objetivo) {
    const Quadro& topo = intencao.quadros.back();
    if (topo.terminou() && topo.evento.literal.predicado == objetivo.predicado) {
        // "+!g <- ...; !g." (repetir até conseguir): o plano velho já acabou e
        // seria só lixo na pilha. Tirando, o laço pode rodar a partida toda.
        intencao.quadros.pop_back();
    }
    empilhar_plano(intencao, Evento(NOVO_OBJETIVO, objetivo));
}

// A intenção está tentando alcançar este objetivo (em qualquer nível da pilha)?
bool Agente::persegue(const Intencao& intencao, const Crenca& objetivo) const {
    for (const Quadro& quadro : intencao.quadros) {
        if (quadro.evento.tipo == NOVO_OBJETIVO && unificar(objetivo, quadro.evento.literal, {})) {
            return true;
        }
    }
    return false;
}

// ----- falhas -----------------------------------------------------------------------

// O plano de cima falhou: se ele perseguia um objetivo g, o objetivo g falhou.
void Agente::falhar_quadro_do_topo(Intencao& intencao) {
    Evento evento = intencao.quadros.back().evento;
    intencao.quadros.pop_back();
    if (evento.tipo == NOVO_OBJETIVO) {
        tratar_falha(intencao, evento.literal);
    } else {
        anotar("intencao abandonada");
        intencao.quadros.clear();
    }
}

// Procura um plano -!objetivo. Se não há, a falha sobe para o plano que pediu o objetivo.
void Agente::tratar_falha(Intencao& intencao, const Crenca& objetivo) {
    Evento evento(OBJETIVO_FALHOU, objetivo);
    std::optional<Opcao> opcao = primeiro_aplicavel(evento);
    if (opcao) {
        anotar(evento.texto() + " -> plano " + std::to_string(opcao->plano.numero));
        intencao.quadros.push_back(Quadro(opcao->plano, opcao->ligacoes, evento));
        return;
    }
    anotar("ninguem trata " + evento.texto());
    if (!intencao.quadros.empty()) {
        falhar_quadro_do_topo(intencao);
    } else {
        anotar("intencao abandonada");
    }
}

// ----- rastro -----------------------------------------------------------------------

void Agente::anotar(const std::string& texto) const {
    if (mostrar_rastro) {
        std::cout << "  [" << nome << "] " << texto << "\n";
    }
}

}  // namespace bdi
