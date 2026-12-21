# BLIP Architect 2.1.2 • evidências e limites

A versão 2.1.0 já possuía compilador, controle de escopo, verificação de propriedades, simulação por mocks e contratos de API. A revisão do perfil alper verificava individualmente chamadas existentes, mas não provava que todos os nove estados necessários estavam presentes ou que os dois caminhos de consulta seguiam o contrato do caso. O perfil separado alper-renovacao-hml faz essa comparação sem impor regras de um cliente a outros bots.

## Reprodução local

O arquivo evaluations/alper-hml-evidencia.json contém apenas a matriz, identificadores técnicos, totais e hashes canônicos. As instruções para reconstruí-lo estão em docs/GUIA.md. Os dois exports privados e a coleção original ficam fora do pacote.

O teste com os exports da Alper Network preservou 152 estados, modificou quatro, incluiu nove e removeu zero. As 27 verificações estáticas e 11 rotas simuladas passaram. Cinco mutações negativas foram bloqueadas em cópias do candidato. Elas substituíram o objeto de entrada do PDF por uma propriedade, repetiram o retry, mudaram optin, introduziram corpo no GET e alteraram um bloco fora do escopo.

O validador apontou nove itens de revisão. São três avisos CONTENT_LINK, um DYNAMIC_TARGET, um LEGACY_NAME, dois CHECK_ES5 e dois RENDER_REQUIRED. Verifique as ligações de conteúdo e o destino dinâmico no Builder, os scripts no motor do bot e o menu renderizado no WhatsApp. Os testes de rota usam mocks de HTTP e saídas de script. Não houve execução do JavaScript do cliente, publicação, consulta de apólices, acesso a filas ou envio de mídia.

A coleção com 208 requisições foi percorrida em cinco páginas do catálogo. O inventário sinalizou 81 ocorrências de cabeçalhos potencialmente sensíveis com valores literais. Esse total não equivale a chaves distintas nem confirma validade. Use uma cópia saneada, revise também variáveis, autenticação herdada e exemplos de resposta e rotacione credenciais reais ainda válidas.

O teste local passou pelo contrato do host, a leitura do arquivo de repositório e a captura do adaptador, com o endpoint ASGI em processo e credencial descartável. O ambiente de execução do Coolify e a instalação das dependências em produção ainda precisam de homologação.

## Piloto por MCP

Execute python -m pytest -q tests/test_design_menu.py. O teste local compila os textos sintéticos, valida a saída, cobre as três jornadas e rejeita interpolação de segredo. Para o ensaio com a conta, use docs/CASO-FIGMA-WORK2.md e o arquivo NDJSON exportado pelo Beholder. A prova de integração local usa respostas simuladas e não constitui homologação no Figma ou Builder do cliente.
