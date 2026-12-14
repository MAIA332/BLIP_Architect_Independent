# BLIP Architect 2.0.0

Use este guia com o executor portátil v2. O especialista cria JSON, revisa exports, calcula diferenças e testa jornadas por simulação. Uma instalação representa um cliente e um bot. Mantenha instalações distintas para homologação e produção.

## 1. Atualizar e instalar

1. Sobre a base independente 1.2.0, extraia o diferencial na raiz. Verifique DIFERENCIAL.json. Atualize primeiro o Van Gogh. Mantenha um backup de cada versão e da chave de criptografia.
2. Confira o conteúdo de registry.example.json. Mescle a entrada em NEVE_PLUGIN_ADAPTERS_JSON no Core, sem substituir as demais. Em NEVE_PLUGIN_KEYS_JSON, defina a referência NEVE_ADAPTER_ARCHITECT_KEY com um segredo exclusivo de pelo menos 32 caracteres. Use o mesmo valor em BLIP_ADAPTER_KEY somente no serviço do plugin. Nunca envie chaves ao modelo.
3. Descubra a rede privada criada pelo Compose do Van Gogh com `docker network ls --filter label=com.docker.compose.network=vg-plugins`. Defina VG_PLUGIN_NETWORK com o nome exato. No projeto do plugin execute `docker compose -f compose.adapter.yml up -d --build`. No Coolify configure o mesmo arquivo e rede no host do Core. Não exponha a porta 8799 ao público. Mantenha BLIP_WRITE_TARGETS vazio.
4. Em Plugins, sincronize o repositório do especialista, confirme o SHA, revise o manifesto e publique 2.0.0. Ative Work e, se desejado, Chat. O importador não instala o contêiner. Em Especialistas selecione a release e instale com client_key exclusivo, por exemplo laboratorio-hml. Reinstalar com a mesma chave troca a versão da instalação. Finalize primeiro os trabalhos antigos.
5. Abra o executor e use **Verificar versão do adaptador**. Confirme 2.0.0. Faça primeiro os testes locais sem credenciais BLIP. Se o painel exigir autorização de escrita para um cálculo, pare e confira safe_operations no Core. O guia da versão atual aparece no Arquivo em Plugins. Arquive a página histórica de versões antigas se ainda estiver visível.

## 2. Criar um fluxo

Envie como artefato JSON a solução abaixo. Escolha **Compilar solução em artefatos por bot** (flow.compile), deixe os argumentos como objeto vazio e execute. Baixe a saída indicada em outputs. Selecione a saída pelo hash para as próximas operações.

```json
{"schema_version":"1.0","bots":[{"id":"main","role":"main","start":"hello","states":[
{"id":"hello","messages":["Digite sair para finalizar."],"transitions":[{"to":"goodbye","conditions":[{"source":"input","comparison":"equals","values":["sair"]}]}],"fallback":"hello"},
{"id":"goodbye","input":false,"messages":["Até logo!"],"terminal":true}
]}]}
```

Para múltiplos bots use examples/solution.json. A ordem dos nomes em bots corresponde à ordem de outputs. Configure manualmente o roteador e os destinos entre bots. O compilador aceita mensagens, entrada, transições, fallback, SetVariable, MergeContact, TrackEvent, Redirect, ExecuteScript, ExecuteScriptV2, ExecuteBlipFunction e ProcessHttp dentro do subconjunto validado. Use actions com type, settings e when igual a enter ou leave. Referencie recursos e mantenha segredos fora do JSON.

Para Figma use figma.interpret com a exportação e figma.generate com mapping explícito por figma_node_id. **Carregar exemplo** mostra o contrato. Substitua os IDs, fallback e destinos. Valide texto e interações no canal. Em coleções Postman use postman.catalog e api.blueprint com request_index começando em zero. Confira método, URL, cabeçalhos por recurso e variáveis de resposta. O catálogo não executa chamadas.

## 3. Manter um export existente

1. Guarde o arquivo original fora da plataforma. Remova dados pessoais e segredos. O executor recebe objetos JSON até 20 MiB. A validação de referência aceita até 8 milhões de bytes em JSON compacto e 2 mil estados. Não divida um export ao meio. Separe bots completos se necessário.
2. Selecione o original e execute reference.analyze e flow.validate. Examine error_count, warning_count e external_functions. A análise lê JavaScript como árvore sintática, confere função de entrada, número de parâmetros e retorno. Um identificador externo exige revisar a função no portal. Ausência de erros não garante execução correta ou aceitação pelo Builder.
3. Em graph.index inspecione páginas de 40 blocos. Clique no ID e execute novamente para listar nomes, comprimentos e hashes. Para baixar um campo integral use `{"state_id":"hello","field":"$enteringCustomActions"}`. O arquivo gerado é um fragmento para revisão e não deve ser importado como fluxo.
4. Em flow.edit, altere só o campo desejado. Exemplo de argumentos

```json
{"patches":[{"state_id":"hello","field":"$title","value":"Boas-vindas"}]}
```

5. Em graph.edit preencha identificador e destino. Os botões preparam comandos para criar, remover, conectar, desconectar, redirecionar a saída padrão ou reconectar. Revise a ordem e execute. Para inserir um bloco entre dois estados do exemplo use

```json
{"operations":[
{"op":"add","id":"confirmar","state":{"$title":"Confirmar saída"}},
{"op":"reconnect","id":"hello","index":0,"from":"goodbye","to":"confirmar"},
{"op":"default","id":"confirmar","to":"goodbye"}
]}
```

O índice começa em zero. A reconexão verifica o destino anterior. A raiz é protegida. Para desfazer a inserção nesse exemplo use `{"operations":[{"op":"remove","id":"confirmar","to":"goodbye"}]}`. Destinos dinâmicos dentro de scripts não são reescritos. Os campos de extensão fora da edição são preservados. A serialização pode alterar espaços e ordem das chaves.

6. Em graph.compare mantenha o original selecionado e escolha a saída como versão posterior. Confira blocos adicionados, removidos, campos alterados, destinos e dependências indiretas. O impacto é estimado pelas arestas estáticas. Veja metadata_changed para mudanças no envelope. Execute flow.validate novamente na saída. Para avançar nas páginas de índice ou comparação, prepare a página e execute.

## 4. Testar jornadas

No artefato inicial da seção 2, execute flow.simulate com `{"inputs":["sair"],"expected_path":["hello","goodbye"],"expected_reason":"terminal"}`. Para testar abandono use `{"inputs":[],"expected_path":["hello"],"expected_reason":"abandoned"}`. Uma entrada vazia ou nula ocupa uma posição na lista. Teste retorno ao menu, repetição e saída. Um limite de 60 passos interrompe ciclos.

Cada ação simulada tem uma chave no formato identificador, fase e índice a partir de zero, separados por dois-pontos. No exemplo abaixo o primeiro ProcessHttp ao entrar em consulta escreve o status e o corpo em variáveis. Substitua os IDs pelos do seu fluxo.

```json
{"start":"consulta","context":{"proximo":"sucesso"},"inputs":["ok"],"mocks":{"consulta:enter:0":{"status":200,"body":{"found":true}}},"expected_path":["consulta","sucesso"],"expected_reason":"terminal"}
```

Repita com 500 e "timeout", alterando o caminho esperado. Para um script que produz variável, use `{"value":"resultado fictício"}` como resposta. Para uma ação sem variável de saída use `{"context":{"status":"ok"}}`. As condições aceitam input ou context com variable. Um destino como {{proximo}} exige o vínculo no contexto. Uma expressão composta ou ação não suportada requer ensaio manual. Não se executa código enviado pelo cliente.

Em desk.simulate carregue o exemplo e substitua at, timezone, schedule, closures, queue e agents. Valide feriado, turno noturno, horário fechado e lista vazia. Na simulação integrada inclua esse objeto em desk, acrescente address igual ao Redirect e use contact.extras.Team ou Team igual à fila. Teste expected_reason igual a handoff ou no_agents. A simulação não abre tickets.

## 5. Studio Work 2

Ative a mesma versão em Work. Em uma missão nova mencione @blip-architect, selecione o cliente para autorizar fontes aprovadas e escolha o arquivo. Apenas os 13 cálculos são disponibilizados ao modelo. Para uma missão de manutenção use

> @blip-architect Analise o export autorizado, valide scripts e saídas, altere apenas o título de hello para Boas-vindas, compare com a base, simule a saída e informe IDs, hashes e recibos. Não publique.

Baixe as versões na mesma instalação. As saídas ficam no executor e não substituem arquivos do repositório automaticamente. Para orquestração declarativa, substitua o ID do artefato em workflows/generate_and_review.json e use o plano em Especialistas. O exemplo valida a primeira saída. Repita para os demais bots.

## 6. Homologação obrigatória em bot descartável

1. Configure contract_id apenas com o identificador do contrato, builder_bot_id com o identificador simples do bot e bot_key com a chave HTTP específica. Não use a chave de um roteador diferente. Execute e2e.connectivity. Confira o bot e anote draft_sha256. A resposta deve indicar sucesso, repetir o ID do comando e identificar o bot esperado em to. Se o tenant usar outro formato, interrompa a liberação e valide o contrato de resposta.
2. Faça uma exportação de segurança. Valide o candidato com flow.validate. Anote sha256 do relatório canônico, que pode diferir do hash dos bytes enviados. Confirme as funções externas, os recursos, as APIs e o caminho de atendimento. Não avance com dependências sem revisão.
3. No adaptador autorize somente o par descartável em BLIP_WRITE_TARGETS, por exemplo contrato-hml/bot-hml. Recrie o serviço. Em publish.stage selecione o candidato e informe expected_sha256 com o hash do rascunho remoto e reviewed_sha256 com o hash canônico do candidato. Confira destino, instalação, release, argumentos e artefato no modal. Digite AUTORIZAR seguido de espaço e do client_key exato. A aprovação expira em dez minutos e vale uma vez.
4. Guarde receipt_id e after_sha256. Releia por e2e.connectivity. Os hashes precisam coincidir. O Core cifra a versão anterior antes da gravação. Em Recibos e recuperação baixe a cópia. Valide manualmente no Builder as mensagens, variáveis, APIs de teste, horários e tickets do Desk. Stage altera somente o rascunho.
5. Em publish.rollback informe `{"source_receipt_id":"ID_DO_STAGE"}` e faça nova aprovação. Confirme pela leitura que o SHA voltou ao valor inicial. Em outro ensaio mude o rascunho no portal antes do rollback e confira a recusa por conflito. Preserve a edição externa e reconcilie manualmente. A conferência por leitura não substitui uma operação atômica no provedor. Evite edições simultâneas por fora do Van Gogh.
6. Em timeout, retorno indeterminado ou falha de releitura, não repita a escrita. Confira o portal e recupere a cópia do recibo. Se a configuração ou release mudou, a restauração automática fica bloqueada. Desabilite BLIP_WRITE_TARGETS ao terminar e registre evidências sem chaves ou informações pessoais.

commands.read usa GET de comandos para destinatários permitidos. commands.write só admite SET de /event-track em Analytics, com autorização. Nunca use dados reais no teste. A publicação do fluxo principal permanece manual. A liberação de produção depende dos ensaios desta seção no tenant e da política de retenção da organização.

### Ensaio assistido opcional

Para um teste imediato de gravação e restauração, em estação confiável execute `python homologar.py --origin https://SEU-VAN-GOGH --installation UUID --artifact UUID --client laboratorio-hml --bot contrato-hml/bot-hml`. Use apenas uma sessão temporária da sua própria conta no prompt oculto e encerre a sessão ao final. A ferramenta confere o destino, pede confirmação da natureza descartável do bot e solicita duas aprovações separadas. Ela não executa a conversa no canal. Interrupção após a primeira aprovação pode deixar o candidato no rascunho. Guarde o recibo e use o procedimento manual de recuperação.
