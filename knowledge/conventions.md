# Convenções do especialista BLIP

O fluxo principal fica isolado do roteador, bot de exceções e atendimento
humano. Todo bloco não terminal deve ter saída condicional ou fallback.
Nunca copie segredos para JSON Builder ou prompts. Ações mutáveis precisam
ser aprovadas antes de gerar. Exemplo importado requer revisão para uso.

Padrão de nomes: `router`, `main`, `exceptions`, `human` para bots; nomes de
estados no padrão snake_case; variáveis de resposta HTTP como `statusConsulta`
e `dadosConsulta`. A ordem de condições importa; sempre simular fallback.
O documento de topologia deve indicar destinos de subbots e configurações manuais.
