# BLIP Architect 3.1.0 • integração e revisão

Aplique sobre 3.0.0. O Van Gogh precisa do diferencial de revisão flexível e da base de referências. Importe o repositório atualizado, publique a versão e selecione-a na instalação. Inicie uma missão nova com a menção do cliente. As missões antigas continuam vinculadas à versão original.

## Fontes aceitas

Em Plugins → Especialista → Instalação em uso, vincule a cópia FIG4 e uma referência técnica sanitizada. A referência é opcional para análise visual. Uma revisão só contém um documento. Para múltiplas APIs, prefira uma especificação consolidada. O catálogo de ferramentas continua disponível para busca de rotas. A documentação do conhecimento consultada pelo Chat não substitui a referência congelada para a compilação.

- OpenAPI 3 e Swagger 2 em JSON ou YAML. Utilize operações com respostas HTTP explícitas, schemas de objeto plano com propriedades primitivas e referências locais simples. O adaptador não resolve URLs externas, herança de schemas, XML, uploads multipart ou modelos aninhados.
- Postman em JSON com corpo raw JSON e exemplos de resposta. A inferência usa tipos dos exemplos. Não executa scripts ou testes de coleção. Exemplos incompletos podem exigir OpenAPI.
- Markdown, TXT e PDFs com camada textual. Escreva método e rota na mesma linha, por exemplo, `GET /orders/{id}`. Essa extração identifica candidatos. Para compilar envie o esquema estruturado. Não há OCR.
- O catálogo usa até 4.096 operações. Rotas duplicadas ficam bloqueadas. Nunca envie credenciais reais, chaves privadas ou dados pessoais em exemplos.

## Ciclo de trabalho

1. Abra a revisão do plugin. Confira as coordenadas, a direção, os textos dos cartões e as notas próximas. A prévia reconstrói a geometria de caixas e extremidades vetoriais do FIG. O traçado pontilhado representa uma hipótese. Fontes, imagens e curvas originais não são reproduzidas.
2. O ranking usa distância da ponta ou da cauda, direção e termos comuns. Barras de decisão e conectores não são destinos finais. A revisão evita sobrescrever uma saída ocupada e elimina retornos incondicionais que fechariam um ciclo. Um conector sobreposto pode duplicar uma ligação existente. Confirme antes de descartá-lo.
3. Use a IA para comparar propostas, inclusive para discordar do ranking. A decisão humana deve considerar o significado da etapa. Rejeitar mantém o bloqueio. Salve a revisão antes de trocar de grupo.
4. Confira a operação proposta e a documentação. Autorize o ensaio por item. No painel do grupo use Retomar compilação. Um PDF isolado ou uma rota sem contrato deixam pendências. Vincule a versão corrigida na instalação, reabra a revisão e marque a nova referência antes de executar.
5. Examine no Beholder a matriz integrations e os campos errors, semantic e qa. A revisão gera um ensaio isolado. Os fluxos de teste usam condições de contexto simuladas para ramos sem regras executáveis. O mapa contém ações, resultados, hashes e contagens. Não constitui um export homologado para importar no tenant.

## Ensaio da versão 3.1

O botão Ensaiar aprovadas verifica as operações já aprovadas e mantém os demais itens abertos. Não compila. O painel aceita recuperação de propostas de outro ensaio da mesma fonte e aprovação em lote após conferência. Nenhuma proposta recuperada recebe autorização automaticamente.

A matriz qa identifica as saídas exercitadas em tested_exits. Cada fim explícito exige um teste terminal. Transferências com fila simulam a entrega ao atendimento. Retornos ao contexto anterior são verificados com e sem sessão. O teste usa um chamador local, sem criar um destino de produção. Uma saída sem evidência mantém o aviso. A validação de um export isolado não herda a comprovação do ensaio.

O leitor aceita listas de primitivas e objetos opacos sem subcampos definidos. Para respostas alternativas use a extensão opcional de schema JSON `"x-variants":{"field":"status","cases":{"ok":["id"],"pending":[]}}`. Declare o campo discriminador e todas as propriedades no mesmo schema. O script recusa variantes desconhecidas e campos obrigatórios ausentes. Datas de consulta em formato date e listas enum de texto são verificadas antes da chamada. Não há validação geral de todo o padrão OpenAPI.

## Contratos, testes e limites

O gerador cria ProcessHttp e ExecuteScript para GET, HEAD, POST, PUT, PATCH e DELETE. Use campos de entrada já disponíveis no contexto com os nomes documentados. Os scripts serializam o corpo e codificam parâmetros simples. A primeira referência de recurso é o endpoint HTTPS completo ou a origem HTTPS quando existem parâmetros dinâmicos. Cabeçalhos usam recursos separados. Autenticação Basic, Bearer e API key em header dependem de provisionamento. OAuth requer token provisionado e não realiza login por conta própria.

O validador testa a estrutura Builder e a sintaxe dos scripts. A simulação local injeta respostas e valores de scripts. Verifica caminhos de sucesso, respostas de erro, timeout e conteúdo inválido. Os testes com Node reproduzem scripts gerados a partir de exemplos sintéticos. A correção automática limita-se a diferenças de tipo demonstráveis no transporte de entradas escalares. Conversões ambíguas, conflitos entre blocos, regras de negócio e vínculo de variáveis externas requerem revisão. Não há envio HTTP ao cliente, criação remota, autorização de rede ou publicação.

Os perfis ativos são default e strict. A matriz histórica de homologação foi isolada em evaluations/legacy_case.py para uso local por homologar_renovacao.py. Migre automações antigas que usavam nomes próprios de perfil antes de mudar de versão.

## Teste

Execute `python -m pytest -q` com as dependências do servidor e de testes instaladas. Instale Node no ambiente de testes para verificar os scripts. Não é uma dependência do adaptador em produção.

Pedido sugerido para o Work2

    @plugin/cliente
    Analise o desenho local completo e a referência técnica da instalação.
    Compare contratos e destinos com as evidências de cada cartão.
    Apresente pendências e aguarde a revisão humana. Registre as decisões
    e simulações no Beholder. Não faça chamadas reais nem publique.
