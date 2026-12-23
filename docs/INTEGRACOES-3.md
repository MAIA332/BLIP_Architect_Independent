# BLIP Architect 3.3.0 • integração e revisão

Aplique sobre 3.2.0. O Van Gogh precisa do diferencial de entrega de arquivos e da base de referências. Importe o repositório atualizado, publique a versão e selecione-a na instalação. Inicie uma missão nova com a menção do cliente. As missões antigas continuam vinculadas à versão original.

## Fontes aceitas

Em Plugins → Especialista → Instalação em uso, vincule a cópia FIG4 e uma referência técnica sanitizada. A referência é opcional para análise visual. Uma revisão só contém um documento. Para múltiplas APIs, prefira uma especificação consolidada. O catálogo de ferramentas continua disponível para busca de rotas. A documentação do conhecimento consultada pelo Chat não substitui a referência congelada para a compilação.

- OpenAPI 3 e Swagger 2 em JSON ou YAML. Utilize operações com respostas HTTP explícitas, schemas de objeto plano com propriedades primitivas e referências locais simples. O adaptador não resolve URLs externas, herança de schemas, XML, uploads multipart ou modelos aninhados.
- Postman em JSON com corpo raw JSON e exemplos de resposta. A inferência usa tipos dos exemplos. Não executa scripts ou testes de coleção. Exemplos incompletos podem exigir OpenAPI.
- Markdown, TXT e PDFs com camada textual. Escreva método e rota na mesma linha, por exemplo, `GET /orders/{id}`. A extração usa títulos de operação, tabelas de campos e exemplos JSON junto aos códigos HTTP. Não há OCR.
- O catálogo usa até 4.096 operações. Rotas duplicadas ficam bloqueadas. Nunca envie credenciais reais, chaves privadas ou dados pessoais em exemplos.

## Contratos automáticos em 3.2

Anexe um PDF textual do cliente ou uma coleção Postman na referência técnica. O plugin converte a documentação em contratos internos sem exigir criação de OpenAPI. Não há envio da documentação integral para um modelo de linguagem. O leitor usa as evidências do documento e o modelo do Work2 pode ajudar a comparar opções da revisão.

- No PDF, use seções com método e caminho, campos obrigatórios e opcionais, cabeçalhos e exemplos JSON de sucesso com código HTTP. O leitor aceita padrões em português e inglês. Tabelas fragmentadas, imagens, XML, listas complexas, consultas opcionais e layouts diferentes podem exigir um exemplo mais claro. Campos inferidos apenas de um exemplo são tratados como presentes naquele exemplo.
- No Postman, exporte a coleção JSON com exemplos salvos em cada requisição. Inclua uma resposta por variante e dados fictícios. O plugin percorre as pastas e identifica autenticação básica, Bearer e chave no cabeçalho. Variáveis em valores JSON devem manter JSON válido. Não anexe arquivos de ambiente com credenciais. O importador de ferramentas e o cadastro de referência técnica têm finalidades diferentes.
- A primeira análise simula até 24 operações únicas com correspondência exata por método e rota. O Beholder registra contract_preflight, contracts_structured e, no ensaio após revisão, integrations[].contract com campos, tipos, ocorrências e linha do texto extraído quando disponível. O mesmo código HTTP pode representar variantes separadas por um booleano ou campo de estado inequívoco.
- Em caso de evidências incompatíveis, confira a operação indicada. Acrescente o exemplo ausente ou corrija o documento de origem e envie outra revisão. Nenhuma chamada de rede é necessária para o ensaio. Credenciais e homologação real continuam externas a esse processo.

## Ciclo de trabalho

1. Abra a revisão do plugin. Confira as coordenadas, a direção, os textos dos cartões e as notas próximas. A prévia reconstrói a geometria de caixas e extremidades vetoriais do FIG. O traçado pontilhado representa uma hipótese. Fontes, imagens e curvas originais não são reproduzidas.
2. O ranking usa distância da ponta ou da cauda, direção e termos comuns. Barras de decisão e conectores não são destinos finais. A revisão evita sobrescrever uma saída ocupada e elimina retornos incondicionais que fechariam um ciclo. Um conector sobreposto pode duplicar uma ligação existente. Confirme antes de descartá-lo.
3. Use a IA para comparar propostas, inclusive para discordar do ranking. A decisão humana deve considerar o significado da etapa. Rejeitar mantém o bloqueio. Salve a revisão antes de trocar de grupo.
4. Confira a operação proposta e a documentação. Autorize o ensaio por item. No painel do grupo use Retomar compilação. Uma rota sem evidência de resposta permanece pendente. Vincule a versão corrigida na instalação, reabra a revisão e marque a nova referência antes de executar.
5. A validação integral sem erros gera um JSON por entrada testada. Um ensaio parcial permanece em revisão. Abra o relatório no Work2 e baixe cada arquivo separadamente. O Beholder registra qa, integrations, exports, hashes e os vínculos por nó. As saídas são cópias, sem publicação.

## Importação e manutenção em 3.3

Importe cada JSON em um bot de homologação separado com backup. Confira a entrada, os cartões e a fila de atendimento. A entrada onboarding e o bloco fallback aguardam uma mensagem e seguem para o início do grafo. As condições de menu usam a entrada. Decisões binárias com um único produtor HTTP e evidência de status usam os resultados das ações. Onde a regra de negócio não foi fornecida, configure as variáveis route indicadas em exports[].setup. Confira ações, agentes e recursos, especialmente o retorno dinâmico à etapa anterior e a navegação entre bots. Os scripts leem os nomes de entrada do contrato. Provisione recursos e autenticação na instalação de destino. Os testes locais não comprovam o comportamento do tenant.

Para aplicar várias mudanças em uma cópia final use action batch com até vinte elementos em steps. Se uma etapa falhar, o lote inteiro é recusado.

Para manutenção selecione o JSON autorizado, sem selecionar um design no lugar dele. Solicite a operação no prompt. A busca literal respeita caixa e conta os campos espelhados do Builder. O escopo all cobre valores de texto, sem renomear chaves. Não altere IDs, variáveis estruturais e destinos com uma troca textual genérica. Use redirect com a origem e destino atuais. O escopo messages sincroniza conteúdo de mensagens e representação visual. Em set_text informe o texto completo e o estado. expected_count e expected_sha256 permitem exigir a contagem física e o hash da base. Uma operação recusada não altera o original. Auditoria final gera um relatório JSON com caminhos e contagens, sem expor os valores. Para auditar antes de corrigir use final false. A manutenção não executa os scripts recebidos.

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
