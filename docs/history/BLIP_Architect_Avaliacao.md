> Histórico da versão anterior. Para instalar e operar a versão 2.0.0, use [o guia atual](../GUIA.md).

# Studio Work 2 e BLIP Architect 1.2.0
## Parecer técnico de prontidão · 14 de dezembro de 2026

**Decisão recomendada — aprovar um piloto assistido em homologação.** A criação de fluxos simples e a edição de campos de estados existentes funcionaram em ambiente local. A automação integral pelo Studio Work 2 e a publicação autônoma em produção ficam fora do escopo aprovado. Para um fluxo do porte do TOPSUN, o caminho demonstrado foi a análise e a edição controlada no adaptador, com revisão do resultado.

### Base avaliada

A árvore do Van Gogh foi conferida contra os arquivos do pacote completo de 14/12 com as alterações de Mars, dashboard e proxy. O plugin independente é a versão 1.2.0. O HEAD incluído no RAR é `c315385f8d7cc0107f33f4fe468411689be5f202`. A cópia de trabalho traz uma alteração em `tests/test_api_reference.py` que ajusta a versão esperada em /health de 1.1.0 para 1.2.0. Foram testados os arquivos enviados.

Reproduzi o formato de arquivo GitHub e usei o importador real do Core. O contrato passou com quatro prompts, nove arquivos auxiliares reconhecidos e 13 capacidades. O SHA-256 do pacote declarativo calculado pelo Core foi `a0bedda0b2d059a8248fad46782fb76d5a4abe4a5b92bfe9ff5a860ccf95f2ef`. Esse valor permite comparação com a release local equivalente. Não identifica a imagem Python efetivamente em execução.

A importação existente foi informada pelo usuário. Não houve acesso ao banco da instância, às credenciais, à imagem do adaptador no Coolify ou a um bot remoto. O parecer cobre o código fornecido e as execuções locais. A prontidão da instalação ativa permanece pendente de confirmação.

## 1. O que funciona e onde operar

| Necessidade | Resultado técnico | Recomendação |
|---|---|---|
| Planejar e revisar no Work 2 | A menção ativa prompts e fixa a release. O worker oferece ferramentas genéricas sobre o snapshot. | Usar para especificar jornadas, testes e diffs em arquivos disponíveis. |
| Executar capacidades pela menção | A chamada direta de flow.validate em invoke_tool retornou PLUGIN_TOOL_NOT_FOUND. | Executar no painel Especialistas ou em missão tipada. |
| Criar a partir de uma especificação | O compilador independente gerou quatro fluxos com seis estados no exemplo do pacote. Todos passaram na validação estática. | Usar o formato suportado e completar roteamento e integrações na homologação. |
| Criar com Figma | O Core recebeu o JSON, o adaptador compilou dois estados com mapeamento e o Core gerou um novo arquivo. | Informar IDs de frames, transições, condições e fallback. Revisar aparência e comportamento no canal. |
| Manutenção pontual | Alterar um título preservou todo o restante no exemplo e no export real de homologação. | Validar antes e depois e exigir comparação estrutural. |
| Adicionar ou remover blocos | flow.edit substitui campos de estados existentes. Não possui operações completas de edição do grafo. | Editar no Builder ou em cópia versionada e reenviar para análise. |
| Conectar APIs | Catálogo Postman e geração de uma ação ProcessHttp demonstrados para comando compatível. | Revisar recursos, variáveis, corpo e saídas. Exercitar o serviço real separadamente. |
| Desk e filas | A simulação distinguiu atendimento disponível, ausência de agentes, fora do horário e fechamento. | Confirmar o roteamento com filas e agentes reais em homologação. |
| Publicação | Gravação e reversão de rascunho têm testes com transporte simulado. Publicação principal ao vivo está bloqueada no adaptador. | Publicar manualmente só após aceite e reserva da versão anterior. |

## 2. Resultados no TOPSUN de homologação

Usei uma cópia local do export TOPSUN de consultas de datas e vistoria. Nenhuma chamada ao cliente, execução dos scripts do fluxo ou envio à BLIP foi feito. Os arquivos de entrega não incluem esse export ou suas credenciais.

| Verificação | Resultado observado | Interpretação |
|---|---|---|
| Entrada | 419.375 bytes, 141 estados, envelope flow e globalActions | Amostra de manutenção com ações e rotas reais. |
| Integridade do grafo | 0 erros bloqueantes e 172 avisos | Validação estrutural aprovada com ressalvas. |
| Ações | 98 ocorrências fora da lista reconhecida | 42 MergeContact, 28 TrackEvent, 17 ExecuteScriptV2, 6 ExecuteBlipFunction e 5 ForwardToAgent. A presença do aviso não significa que a BLIP rejeitará a ação. |
| Alcance | 73 estados não alcançados pela travessia estática e 1 destino dinâmico | Verificar contexto e entradas alternativas antes de considerar qualquer bloco órfão. Não remover automaticamente. |
| JavaScript | 98 scripts verificados com Node, 0 erros sintáticos, 0 ignorados | Não se validaram tipos dos parâmetros, valores de retorno, compatibilidade do motor BLIP ou regras de negócio. |
| Edição | Uma substituição de $title em memória e igualdade profunda com a alteração esperada | Preservação semântica demonstrada para esse único campo. Não comprova equivalência binária ou de toda edição possível. |
| Simulação | context_conditions_not_simulated | A jornada depende de condições além do simulador de entradas. |
| Ingestão no projeto | PROJECT_NO_INDEXABLE_FILES em ZIP contendo só o export | A linha única ultrapassa 3.000 caracteres. Com indentação de um espaço restaram linhas de até 6.536 caracteres. Com dois espaços o arquivo também excedeu 600.000 bytes. |

O relatório completo de validate_builder contabilizou os 172 avisos. A operação portátil flow.validate retornou somente os primeiros 80. O painel ainda limita a prévia a 18.000 caracteres. Para uma auditoria completa, rode a validação local e inspecione o relatório salvo. Os 98 scripts verificados e os 98 avisos de ação são contagens diferentes que coincidiram nesta amostra.

**Teste de controle.** Um destino estático inexistente foi rejeitado. Ao introduzir JavaScript sintaticamente inválido apenas em um fluxo fictício, flow.validate continuou aprovando o grafo. A CLI check-js-syntax detectou o erro. A checagem separada de JavaScript é indispensável para esse tipo de manutenção.

## 3. Onde a integração se interrompe

### Work 2, Chat e base do cliente

A rota /studio/work monta Work2Studio. A API resolve a menção, verifica ativação e fixa plugin_release_id. O worker recupera a release e o engine injeta a especialidade. Na execução, invoke_for_work delega para invoke_tool, que procura manifest.tools. O BLIP Architect declara essa lista vazia. Tanto a consulta a ferramentas no Chat quanto a do Work usam essa lista. O manifesto separa as capacidades em capabilities.

A base de conhecimento é outra ligação independente. A API permite specialist_installation_id e exige coincidência de proprietário e release. O formulário Work2Studio atual não envia esse identificador. Ao selecionar o plugin, o usuário não recebe automaticamente o acervo privado da instalação. A área de evidências portáteis tampouco é montada como uma pasta do Work 2.

Fontes no Van Gogh: apps/web/components/work2-studio.tsx, services/core/app/work2/api.py, worker.py, engine.py, plugins/service.py, plugins/chat.py e plugins/specialist_features.py.

### Instalação e adaptador

O importador guarda dados declarativos e recursos permitidos. O código Python do RAR precisa de implantação separada. O Compose oferece NEVE_PLUGIN_ADAPTERS_JSON e NEVE_PLUGIN_ADAPTER_BLIP_KEY no Core. Não contém serviço blip-adapter nem injeta, por padrão, NEVE_BLIP_ADAPTER_URL e NEVE_BLIP_ADAPTER_KEY exigidos para adapter.blip.compile. Os dois caminhos podem apontar para a mesma instância. Testar somente /health não prova autenticação ou vínculo de uma instalação.

A orquestração aceita etapas plugin.operation e adapter.blip.compile. A primeira registra o recibo da operação. A segunda gera um artefato de missão. Não há encadeamento automático de todo resultado anterior na próxima entrada. A dependência define a ordem. Uma etapa work2.request exige aprovação própria pelo endpoint de etapas. A tela inspecionada de missões não apresenta um botão específico para essa aprovação.

Fontes no Van Gogh: compose.coolify.yml, plugins/specialist_runtime.py, specialist_production_api.py, portable_runtime.py e portable_api.py em services/core/app/plugins, além de apps/web/components/specialist-workbench.tsx.

### Limites de processamento e fidelidade

| Caminho | Limite ou condição relevante |
|---|---|
| Ingestão de projetos | 600.000 bytes por arquivo e 3.000 caracteres por linha. Com outros arquivos elegíveis, o export pode simplesmente faltar na árvore. |
| Work 2 | 600.000 caracteres por arquivo. repo.read reduz conteúdo a 22.000 caracteres por leitura. |
| Executor portátil | 20 MiB de upload e até 100.000 bytes de argumentos em JSON canônico. A etapa posterior pode impor limites menores. |
| Análise de referência | Até 8.000.000 bytes reserializados e 2.000 estados. |
| Catálogo Postman | Até 8.000.000 bytes reserializados e 3.000 operações. |
| Validação e edição | Validador comum usa até 250 estados. Edição permite 150 substituições por solicitação e oito campos por estado como opções. |
| Compilador | Até 16 bots e 250 estados por bot. Ações tipadas SendMessage e ProcessHttp. Comparações de entrada equals, contains e exists. |
| Compilação tipada pelo Core | Documento serializado de até 350.000 caracteres, resposta de até 2.000.000 bytes e armazenamento de artefato de até 1.000.000 bytes. |
| Verificação JavaScript | CLI independente com Node. Até 400 scripts, textos acima de 100.000 caracteres ignorados e verificação limitada a sintaxe. |

Um arquivo sintético com um campo adicional de 1,3 milhão de caracteres passou por upload, edição e recuperação no ensaio local. Isso não comprova o limite do proxy público e tampouco representa um teste de carga com centenas de estados. Não dimensionar o ambiente apenas pelo tamanho aceito no upload.

Fontes: project_ingest.py, work2/protocol.py e plugins/portable_api.py no Core. No pacote independente, blip_architect/builder.py, portable.py, reference.py, js_static.py, figma_generate.py, postman_catalog.py e api_blueprint.py.

## 4. Operação e proteção de dados

**Controles verificados no código.** Separação por dono e instalação, release fixada e verificada por hash, criptografia das configurações e uploads, lista de operações seguras definida pelo operador, aprovação de escrita com validade de dez minutos e consumo único. A aprovação vincula instalação, release, configuração, argumentos e arquivo. Gravações concorrentes usam trava por proprietário e instalação. O rollback confere snapshot e hash do rascunho atual.

**Pontos a resolver antes de operar com clientes.**

- A chave e o contrato selecionam a conexão. builder_bot_id e desk_key não são usados para confirmar separadamente o bot ou escolher a chave no envio inspecionado. Validar a identidade remota antes de gravar e evitar duas instalações apontando para o mesmo bot.
- O Core entrega a configuração da instalação ao adaptador inclusive para cálculos. Reduzir os campos enviados por operação. Manter uma instalação de análise sem credenciais reais e restringir a rede do adaptador.
- O Core grava resultados de operações em JSON antes da filtragem de exibição. O snapshot anterior de stage é cifrado, mas isso não garante que respostas de comandos e outros resultados estejam saneados em repouso. Definir retenção e mascaramento antes do uso de dados reais.
- O painel portátil mantém estado de formulário e seleção ao trocar de instalação. Exigir nova conferência de cliente e limpar valores, arquivo, argumentos e recibos na troca. O controle do servidor por instalação continua necessário.
- Uma falha de transporte após uma escrita pode deixar estado indeterminado. Reconciliar por leitura antes de repetir. Uma restauração por recibo pressupõe stage concluído e registrado. Guardar backup externo antes de qualquer escrita.
- A validação do compilador e a simulação não cobrem a execução do motor BLIP. Não conceder aprovação produtiva com base apenas em valid=true ou em um teste de conectividade.

## 5. Homologação proposta

| Prioridade | Trabalho | Evidência para aceitar |
|---|---|---|
| P0 | Confirmar a release e implantar o adaptador isolado. Configurar ambos os caminhos do Core. | Conferir versão, executar a amostra sem segredos, baixar o resultado e comparar o hash. |
| P0 | Integrar instalação e ações de cálculo ao Work 2 com autorização do usuário. | Uma missão fixa cliente e release, consome somente fontes aprovadas e produz recibo de validação do mesmo arquivo. Outra conta não obtém acesso. |
| P0 | Tratar exports minificados e scripts longos por representação estruturada. | O export de 141 estados entra sem perda, a ferramenta identifica cada estado e a remontagem preserva tudo fora do diff. |
| P0 | Reforçar segregação de credenciais, conferência do bot, retenção e auditoria. | Ensaiar troca de cliente, recusa de aprovação vencida, gravação concorrente e recuperação no ambiente de teste. |
| P1 | Validar scripts, condições de contexto, referências dinâmicas, APIs e Desk. | Cobrir entrada válida, vazia, nula, erro, timeout, desistência, ausência de agente e transferência com Team correto. |
| P1 | Testar stage e rollback em bot descartável, com aprovação específica. | Reler o rascunho, comparar hashes, verificar bloqueio quando um terceiro edita e recuperar a versão esperada. |
| P2 | Evoluir o editor para criação, remoção e reconexão de estados com comparação visual. | Diff legível por bloco e teste de ida e volta em exports de diferentes clientes. |

## 6. Evidências e entregas

- 30 testes do pacote BLIP Architect, 132 testes selecionados do Core e 30 testes Web relacionados a Plugins e Arquivo passaram. Não foi executada a suíte integral do Van Gogh.
- O teste Web antigo exigia um botão de importação indisponível e caminhos absolutos de outra máquina. A falha também ocorreu na base anterior. Atualizei o teste para usar as dependências do projeto e verificar prévia, revisão e commit esperado do importador existente. Restaurei o Markdown ausente do manual geral a partir do texto já embarcado no Core.
- Exercitei oito operações distintas de cálculo com adaptador HTTP local, Core real, chave temporária, criptografia e persistência simulada. As chamadas externas de cliente, stage e rollback não foram executadas contra a BLIP. Os testes de stage e rollback do pacote usam uma implementação simulada de transporte.
- TypeScript, build de produção Web e integridade de imports do Core passaram. A inserção do guia foi testada com PostgreSQL embarcado, duas contas e uma página personalizada. O guia abriu pela árvore e pelo atalho no navegador local com a API de sessão e páginas simulada.
- A entrega altera documentação, atalhos e testes. Não modifica o protocolo do Work 2, o manifesto, as permissões ou o adaptador. Para o diferencial, aplicar sobre a versão Mars de 14/12 e reconstruir Core e Web. A subseção aparece ao carregar o Arquivo Neve. Não há migração adicional para esta atualização.
