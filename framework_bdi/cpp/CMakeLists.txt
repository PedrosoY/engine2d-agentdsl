cmake_minimum_required(VERSION 3.14)
project(framework_bdi CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Os comentários têm acentos: o MSVC precisa saber que os arquivos são UTF-8.
if(MSVC)
    add_compile_options(/utf-8 /W4)
else()
    add_compile_options(-Wall -Wextra)
endif()

# A biblioteca
add_library(bdi
    src/crencas.cpp
    src/planos.cpp
    src/agente.cpp
    src/ambiente.cpp
    src/asl.cpp
)
target_include_directories(bdi PUBLIC include)

# Os exemplos leem os .asl da pasta framework_bdi/agentes (a mesma da versão em Python)
set(PASTA_AGENTES "${CMAKE_CURRENT_SOURCE_DIR}/../agentes/")

# O exemplo da fábrica de sorvete
add_executable(sorveteria exemplos/sorveteria.cpp)
target_link_libraries(sorveteria bdi)
target_compile_definitions(sorveteria PRIVATE PASTA_AGENTES="${PASTA_AGENTES}")

# O exemplo dos tutoriais (Tutorial_BDI_Cpp.pdf): o robô de limpeza
add_executable(robo_limpeza exemplos/robo_limpeza.cpp)
target_link_libraries(robo_limpeza bdi)
target_compile_definitions(robo_limpeza PRIVATE PASTA_AGENTES="${PASTA_AGENTES}")

# O jogador do RoboCup Soccer Simulation 2D (precisa de sockets: no Windows, a ws2_32)
add_executable(robocup exemplos/robocup.cpp)
target_link_libraries(robocup bdi)
target_compile_definitions(robocup PRIVATE PASTA_AGENTES="${PASTA_AGENTES}")
if(WIN32)
    target_link_libraries(robocup ws2_32)
endif()

# Os testes (sem framework externo)
add_executable(testes testes/testes.cpp)
target_link_libraries(testes bdi)
target_compile_definitions(testes PRIVATE PASTA_AGENTES="${PASTA_AGENTES}")

enable_testing()
add_test(NAME testes COMMAND testes)
