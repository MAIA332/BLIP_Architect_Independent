## 7. Revisão e edição por escopo

As oito operações specialist são cálculos sem rede. Selecione o artefato do cliente correto. Use os IDs com pontos no Studio e no Work 2. No protocolo do adaptador troque o ponto pela barra. O Core vincula o artefato e a instalação. Nunca envie chaves ou um export inteiro nos argumentos. O limite de argumentos do host é 100.000 bytes.

### specialist.index

Aceita um export. Retorna o SHA-256 canônico do documento e até 40 registros por página com variáveis, ações, nomes de encaminhamentos e impressões digitais de scripts e rotas HTTP. Use offset ou filtre por state, variable e action. Exemplo `{"action":"ProcessHttp","offset":0}`. O índice é calculado por chamada sem estado compartilhado. Para obter o hash de um campo use graph.index com state_id. Faça a recuperação de fontes aprovadas no mecanismo do Van Gogh antes de propor uma mudança.

### specialist.audit e specialist.diff

Use audit para um documento e diff para comparar a base selecionada com o artefato indicado por comparison_artifact_id. A comparação usa a versão que o Core carrega na mesma instalação. Nunca inclua _server_comparison manualmente no Studio. A página de mudanças usa offset. As ocorrências usam findingOffset em incrementos de 40. O resultado traz blocked, error_count, counts e achados com bloco e caminho. O cálculo de impacto usa arestas explícitas. Destinos dinâmicos ainda exigem simulação.

```json
{"comparison_artifact_id":"ID_CANDIDATO","allowedStates":["consulta","resultado"],"profile":"alper"}
```

Alterar metadados do envelope, remover blocos, mover a raiz ou sair do escopo bloqueia a revisão de diferenças. As funções antigas de edição permanecem disponíveis para manutenção intencional. Em diff, só as diferenças passam pelas regras adicionais, enquanto a validação estrutural percorre o candidato. O modo alper torna estritas verificações de cartões, credenciais, handoffs, menus estáticos e GET de renovações. Diferencie avisos herdados de regressões. A análise genérica restringe @ nas entradas e sublinhado nos retornos de scripts. Um nome legado com inicial maiúscula gera revisão. A comparação estrita também trata novos retornos fora de lowerCamelCase como erro.

### specialist.plan

Use o hash canônico da base de specialist.index e uma lista explícita de blocos. Até 80 operações e 200 IDs em uma transação local. O resultado é um novo documento. Para repetir sobre a saída, mantenha a base e informe resultSha256 com o hash da saída já conferida. Nesse caso o adaptador valida o hash e reconhece o resultado sem aplicar de novo. Uma operação que falha não retorna um artefato parcial.

```json
{"baseSha256":"HASH_DA_BASE","allowedStates":["resultado"],"profile":"alper","operations":[{"stateId":"resultado","operation":"renameScriptOutput","from":"filtro_data","to":"filtroData","expectedReferences":4}]}
```

- renameScriptOutput exige um produtor, ausência de colisão e quantidade exata de referências. Inclua no escopo os consumidores. Atualiza títulos, variáveis, mensagens e espelhos. Referências ambíguas em código, ações globais ou campos opacos exigem revisão.
- wholeInputs usa phase, index e sourceSha256 de specialist.index. Agrupa entradas como periodo@inicio e periodo@fim no objeto periodo. Cria uma função run que aceita objeto ou texto JSON e chama a função original com os valores em ordem. Aplicável a ExecuteScript clássico com uma declaração function run. Falhas de leitura devolvem false. Confira a semântica de funções recursivas e casos de campos ausentes antes de liberar.
- setText usa index, before e text para atualizar texto simples e o espelho visual. O índice considera a coleção completa de conteúdo, inclusive ações de composição.
- replaceField usa field, beforeSha256 e value. Aceita título, posição, sugestões, conteúdo, condições, destino padrão e ações de entrada ou saída. Substitua o campo integral preservando o que não está em escopo.
- clone usa source, title e position. stateId é o novo ID. Gera IDs locais determinísticos e reata referências internas. Não clona raiz, agentes ou ações locais. Revise saídas e vínculos embutidos em scripts e conecte o clone ao fluxo.
- handoff recebe name, description e target para uma saída sem parâmetros. Atualiza a instrução de sistema, a lista do agente e a condição de saída. Confira conflitos de classificação no ambiente do cliente.

### specialist.verify

Confira até 60 requisitos por execução. Cada regra recebe id, stateId, source e kind. Guarde o mapa de fontes no projeto. A matriz informa a impressão digital da referência fornecida e o resultado, sem reproduzir o texto de origem. A referência é declarada pelo operador e a ferramenta não autentica seu conteúdo.

```json
{"requirements":[{"id":"F1","stateId":"onboarding","source":"Figma quadro 1","kind":"text","text":"Escolha uma opcao"},{"id":"G1","stateId":"onboarding","source":"Fluxo aprovado","kind":"route","target":"end"}]}
```

O exemplo funciona com examples/builder-reference.json. text verifica igualdade literal. route aceita conditions em ordem. output recebe variable. team recebe queue para o extra Team do MergeContact. http exige path sem consulta, method e query com os nomes exatos dos parâmetros. Para comparar também campos de cabeçalho ou o corpo, especifique headers e body com referências, sem segredos. Teste os valores efetivos das datas e a resposta do provedor separadamente.

### specialist.channel e specialist.menu

channel recebe mensagem interativa já renderizada ou seleção LIME imediata. Use expected para comparação exata com a referência aprovada. Inspeciona corpo, quantidade de seções, títulos, descrições, respostas e IDs. Usa contagem conservadora em unidades UTF-16, incluindo símbolos compostos. O resultado é específico à mensagem. Uma validação do export estático não consegue conferir o conteúdo criado em tempo de execução.

menu recebe o artefato examples/menu.json ou equivalente, com a lista base sem Comunicações e as linhas on e off. Produz um artefato de configuração com settings para ExecuteScript e variants para revisão. Mantenha a ação HTTP de preferência antes do script. Mapeie contactSource, menuPreferenceBody e menuPreferenceCode na ordem indicada. Faça o vínculo de saída partnerMenuMessage com SendRawMessage usando {{partnerMenuMessage@mimeType}} e {{partnerMenuMessage@messageDynamic}}. Esse artefato é um modelo de ação, não um export de bot completo.

O script usa optin, com fallback para notificationsEnabled se ausente ou nulo. Um 200 válido seleciona o rótulo. Falha ou preferência desconhecida omite a seção. A consulta de preferência não realiza adesão. Configure separadamente a confirmação, roteando descadastro antes de cadastro e a intenção específica antes de “extrato”. Valide o retorno textual e numérico em cada canal.

### specialist.suite

Envie até 40 objetos de flow.simulate em cases. Exija expected_path e expected_reason para cada caso. stop_at interrompe a simulação ao entrar no estado escolhido com motivo checkpoint, antes dos seus efeitos. mocks aceita uma lista de respostas consecutivas na mesma chave. Projeções de objetos em condições e destinos são resolvidas a partir dos valores simulados. Mockar o retorno de um script não comprova a execução do JavaScript. Conteúdo bruto é atravessado sem envio. Para agentes com ferramentas externas, use um checkpoint e valide no ambiente.

```json
{"cases":[{"start":"onboarding","expected_path":["onboarding","end"],"stop_at":"end","expected_reason":"checkpoint","mocks":{"onboarding:enter:0":{"value":"end"}}}]}
```

Use examples/builder-reference.json. Um caso divergente faz a suíte falhar e mantém a indicação do índice. Para comparar releases execute as mesmas entradas e revise os recibos. Nunca armazene dados de clientes nas fixtures públicas.

### Critérios de liberação

Registre SHA da base e do candidato, mudanças, matriz de requisitos, testes, ressalvas e restauração. Não avance com erro de escopo, destino quebrado ou falha crítica de consentimento. A operação publish.stage revalida o fluxo e compara as alterações com o rascunho antes da gravação. Os relatórios de jornada e requisitos são evidências para a aprovação do operador. Não há publicação automática nem treinamento automático com dados privados.
