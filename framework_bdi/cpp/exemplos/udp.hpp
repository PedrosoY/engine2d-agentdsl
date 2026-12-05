// Uma conexão UDP mínima (Windows e Linux), só para o exemplo do RoboCup.
// Não faz parte da biblioteca bdi: é o "fio" entre o jogador e o servidor.
#pragma once

#include <string>

#ifdef _WIN32
// inet_addr é "antigo" para o Visual Studio, mas existe em todo compilador (inet_pton não).
#define _WINSOCK_DEPRECATED_NO_WARNINGS
#include <winsock2.h>
using Soquete = SOCKET;
using socklen_t = int;
#else
#include <arpa/inet.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>
using Soquete = int;
#endif

class ConexaoUdp {
public:
    // Abre a conexão e diz para onde mandar as mensagens. Espera até 5 s por resposta.
    bool abrir(const std::string& host, int porta) {
#ifdef _WIN32
        WSADATA dados;
        WSAStartup(MAKEWORD(2, 2), &dados);
#endif
        soquete_ = socket(AF_INET, SOCK_DGRAM, 0);
        destino_.sin_family = AF_INET;
        destino_.sin_port = htons(static_cast<unsigned short>(porta));
        destino_.sin_addr.s_addr = inet_addr(host.c_str());   // ex.: "127.0.0.1"
#ifdef _WIN32
        DWORD espera_ms = 5000;
        setsockopt(soquete_, SOL_SOCKET, SO_RCVTIMEO, reinterpret_cast<const char*>(&espera_ms), sizeof(espera_ms));
#else
        timeval espera{5, 0};
        setsockopt(soquete_, SOL_SOCKET, SO_RCVTIMEO, &espera, sizeof(espera));
#endif
        return true;
    }

    void enviar(const std::string& texto) {
        std::string com_fim = texto + '\0';    // o servidor espera o '\0' no fim
        sendto(soquete_, com_fim.c_str(), static_cast<int>(com_fim.size()), 0,
               reinterpret_cast<sockaddr*>(&destino_), sizeof(destino_));
    }

    // Próxima mensagem, ou "" se ninguém respondeu em 5 s.
    // Depois da 1ª resposta o servidor fala por outra porta: passamos a mandar para ela.
    std::string receber() {
        char buffer[8192];
        sockaddr_in remetente{};
        socklen_t tamanho = sizeof(remetente);
        int lidos = recvfrom(soquete_, buffer, sizeof(buffer) - 1, 0,
                             reinterpret_cast<sockaddr*>(&remetente), &tamanho);
        if (lidos <= 0) {
            return "";
        }
        destino_ = remetente;
        buffer[lidos] = '\0';
        return std::string(buffer);            // para no primeiro '\0'
    }

    ~ConexaoUdp() {
#ifdef _WIN32
        closesocket(soquete_);
        WSACleanup();
#else
        close(soquete_);
#endif
    }

private:
    Soquete soquete_{};
    sockaddr_in destino_{};
};
