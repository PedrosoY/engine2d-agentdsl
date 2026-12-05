// Exemplo: um jogador do RoboCup Soccer Simulation 2D feito com a biblioteca bdi.
//
// O jogador está em AgentSpeak: agentes/jogador.asl (o mesmo arquivo da versão em Python).
// A biblioteca não sabe nada de futebol. Tudo do RoboCup fica neste arquivo,
// na classe CampoRoboCup (um Ambiente como outro qualquer):
//   - perceber: transforma o que o servidor mandou ("see") em crenças
//     bola(Distancia, Direcao), bola_no_pe e gol(Distancia, Direcao);
//   - correr, girar, chutar: as ações do .asl, que viram os comandos dash, turn e kick;
//   - entregar: o .send vira um "say" (é o único jeito de falar com o
//     time no RoboCup); quando chega um "hear" de um colega, vira crença.
//
// Quem manda no tempo é o servidor: a cada "sense_body" (um por ciclo de
// 100 ms) o jogador roda agente.ciclo(), que faz no máximo uma ação.
//
// Rodar (com o rcssserver ou com ferramentas/servidor_robocup_falso.py rodando):
//     robocup [host] [porta] [time] [--rastro]
// Para um time inteiro, rode 11 vezes (cada jogador é um programa separado).
// A versão em Python (python/exemplos/robocup.py) faz exatamente o mesmo.
#include <iostream>
#include <optional>
#include <regex>
#include <sstream>
#include <string>

#include "bdi/bdi.hpp"
#include "pasta_agentes.hpp"
#include "udp.hpp"

using namespace bdi;

const size_t TAMANHO_MAXIMO_DO_SAY = 10;   // o servidor corta mensagens maiores (say_msg_size)
const double BOLA_NO_PE = 1.0;             // mais perto que isto, dá para chutar

struct Visto {
    double distancia;
    double direcao;
};

// "12.5" -> 12.5; textos que não são número ficam como estão.
Termo ler_numero(const std::string& texto) {
    try {
        size_t usados = 0;
        double numero = std::stod(texto, &usados);
        if (usados == texto.size()) {
            return Termo(numero);
        }
    } catch (...) {
    }
    return Termo(texto);
}

class CampoRoboCup : public Ambiente {
public:
    ConexaoUdp conexao;
    std::optional<Visto> bola;      // (distância, direção) no último "see", ou nada
    std::optional<Visto> gol;
    std::string lado = "l";
    bool acabou = false;

    // ----- conversa com o servidor -----
    void entrar_em_campo(const std::string& time) {
        conexao.enviar("(init " + time + " (version 19))");
        std::istringstream resposta(conexao.receber());     // (init l 1 before_kick_off)
        std::string init, camisa;
        resposta >> init >> lado >> camisa;
        std::cout << "entrou no time " << time << ", lado " << lado << ", camisa " << camisa << "\n";
        conexao.enviar("(move -10 0)");
    }

    // (see 12 ((g r) 40.1 3) ((b) 5.2 -20) ...) -> guarda bola e gol adversário.
    // A bola fora do cone de visão, mas bem perto, vem como (B): o jogador a sente.
    void ler_visao(const std::string& mensagem) {
        std::string gol_adversario = lado == "l" ? "g r" : "g l";
        bola = procurar(mensagem, "b");
        if (!bola) {
            bola = procurar(mensagem, "B");
        }
        gol = procurar(mensagem, gol_adversario);
    }

    static std::optional<Visto> procurar(const std::string& mensagem, const std::string& objeto) {
        std::smatch achado;
        std::regex padrao("\\(\\(" + objeto + "\\) ([-\\d.]+) ([-\\d.]+)");
        if (!std::regex_search(mensagem, achado, padrao)) {
            return std::nullopt;
        }
        return Visto{std::stod(achado[1]), std::stod(achado[2])};
    }

    // (hear 10 referee time_over) ou (hear 10 -30 our 7 "tenho_bola").
    void ler_audicao(const std::string& mensagem, Agente& agente) {
        std::smatch juiz;
        if (std::regex_search(mensagem, juiz, std::regex("^\\(hear \\d+ referee (\\w+)\\)"))) {
            std::cout << "juiz: " << juiz[1] << "\n";      // play_on, goal_l_1, kick_in_r...
            acabou = juiz[1] == "time_over";
            return;
        }
        std::smatch colega;
        if (std::regex_search(mensagem, colega, std::regex("^\\(hear \\d+ [-\\d.]+ our (\\d+) \"([^\"]*)\"\\)"))) {
            std::istringstream palavras(colega[2].str());
            std::string predicado, palavra;
            palavras >> predicado;
            std::vector<Termo> argumentos;
            while (palavras >> palavra) {
                argumentos.push_back(ler_numero(palavra));
            }
            agente.receber(Crenca(predicado, argumentos), "jogador" + colega[1].str());
        }
    }

    // ----- o que a biblioteca pede -----
    std::vector<Crenca> perceber(Agente&) override {
        std::vector<Crenca> crencas;
        if (bola) {
            crencas.push_back(Crenca("bola", {bola->distancia, bola->direcao}));
            if (bola->distancia < BOLA_NO_PE) {
                crencas.push_back(Crenca("bola_no_pe"));
            }
        }
        if (gol) {
            crencas.push_back(Crenca("gol", {gol->distancia, gol->direcao}));
        }
        return crencas;
    }

    // ----- as ações do jogador.asl (registradas no construtor) -----
    CampoRoboCup() {
        acao("correr", &CampoRoboCup::correr);
        acao("girar", &CampoRoboCup::girar);
        acao("chutar", &CampoRoboCup::chutar);
    }

    void correr(Agente&, double potencia) {
        comando("dash", {potencia});
    }

    void girar(Agente&, double angulo) {
        comando("turn", {angulo});
        lembrar_giro(angulo);
    }

    void chutar(Agente&, double potencia, double direcao) {
        comando("kick", {potencia, direcao});
        bola.reset();               // a bola saiu do pé: só sabemos onde está no próximo "see"
    }

    void comando(const std::string& nome, const std::vector<Termo>& argumentos) {
        std::string texto = "(" + nome;
        for (const Termo& argumento : argumentos) {
            texto += " " + argumento.para_texto();
        }
        texto += ")";
        std::cout << "ciclo " << ciclo_atual << ": " << texto << "\n";
        conexao.enviar(texto);
    }

    // A visão chega a cada 150 ms, mas o corpo age a cada 100 ms. Sem isto, o jogador
    // gira duas vezes com a mesma visão velha e passa do ponto. Então, até o próximo
    // "see", corrigimos de cabeça para onde a bola e o gol ficaram depois do giro.
    void lembrar_giro(double angulo) {
        if (bola) {
            bola->direcao -= angulo;
        }
        if (gol) {
            gol->direcao -= angulo;
        }
    }

    // No RoboCup não dá para escolher quem ouve: o "say" vai para quem estiver perto.
    bool entregar(Agente&, const std::string&, const Crenca& crenca) override {
        std::string texto = crenca.predicado;
        for (const Termo& argumento : crenca.argumentos) {
            texto += " " + argumento.para_texto();
        }
        if (texto.size() > TAMANHO_MAXIMO_DO_SAY) {
            return false;
        }
        conexao.enviar("(say \"" + texto + "\")");
        return true;
    }
};

int main(int argc, char** argv) {
    std::string host = "127.0.0.1";
    int porta = 6000;
    std::string time = "Capivaras";
    bool rastro = false;
    std::vector<std::string> posicionais;
    for (int i = 1; i < argc; i++) {
        std::string argumento = argv[i];
        if (argumento == "--rastro") {
            rastro = true;
        } else {
            posicionais.push_back(argumento);
        }
    }
    if (posicionais.size() > 0) host = posicionais[0];
    if (posicionais.size() > 1) porta = std::stoi(posicionais[1]);
    if (posicionais.size() > 2) time = posicionais[2];

    CampoRoboCup campo;
    campo.conexao.abrir(host, porta);
    Agente jogador = ler_asl(arquivo_de_agente("jogador.asl"), "", rastro);
    campo.adicionar_agente(jogador);
    campo.entrar_em_campo(time);

    while (!campo.acabou) {
        std::string mensagem = campo.conexao.receber();
        if (mensagem.empty()) {
            std::cout << "o servidor parou de responder\n";
            break;
        }
        if (mensagem.rfind("(see ", 0) == 0) {
            campo.ler_visao(mensagem);
        } else if (mensagem.rfind("(hear ", 0) == 0) {
            campo.ler_audicao(mensagem, jogador);
        } else if (mensagem.rfind("(sense_body ", 0) == 0) {
            campo.ciclo_atual = std::stoi(mensagem.substr(12));
            jogador.ciclo();                            // um ciclo do servidor = um ciclo do agente
        }
    }
    std::cout << "fim de jogo\n";
    return 0;
}
