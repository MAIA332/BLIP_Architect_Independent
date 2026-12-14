> Histórico da versão anterior. Para instalar e operar a versão 2.0.0, use [o guia atual](../GUIA.md).

# Criar e manter fluxos no Builder

**BLIP Architect 1.2.0 · Studio Work 2 e Plugins · 14/12/2026**

Use o [Studio Work 2](/studio/work) para planejar, revisar e alterar arquivos do projeto. Use o [executor em Plugins](/plugins) para executar uma operação do BLIP Architect sobre um arquivo de um cliente. A aprovação final da jornada é feita no Builder de homologação.

> Para uma primeira experiência sem acesso ao bot, siga as seções 1, 2 e 3. Você criará dois blocos a partir de um exemplo Figma e mudará o título de um deles. A demonstração usa somente dados fictícios e não escreve na BLIP.

## 1. Conferir a versão e o cliente

1. Abra **Plugins → Seus plugins → BLIP Architect**. Confira o identificador `@blip-architect`, a versão 1.2.0 e a origem do código. Se a importação já aparece, evite duplicá-la.
2. Na aba **Publicação**, confira a release. Se ainda estiver em rascunho, revise os prompts e o manifesto, salve e clique em **Publicar versão**. Isso disponibiliza a versão do plugin no Van Gogh. O bot permanece inalterado.
3. Ative **Work 2** para usar a menção no Studio. Ative Chat separadamente se desejar. Missões existentes conservam a versão fixada.
4. Em **Especialistas → Instalar release por cliente**, selecione a versão e um identificador de homologação, como `loja_hml`. Clique em **Instalar versão** somente se necessário. Reutilizar o identificador pode atualizar a versão daquela instalação. Separe clientes e ambientes.
5. Confirme **Instalação em uso** e o cliente indicado em **Executor portátil**. Espere a lista de arquivos atualizar. Ao trocar de cliente, recarregue a tela, selecione novamente o cliente e confira arquivo, argumentos e recibo antes de agir.
6. Verifique se há 13 capacidades. O catálogo vem do manifesto. A primeira execução de cálculo confirma se o adaptador está acessível. Se uma análise pedir autorização de escrita, pare e confira o registro da seção 9.

**Configuração mínima.** A análise local de arquivos, o exercício Figma e a simulação Desk dispensam credenciais do bot. O Core precisa de criptografia configurada e de comunicação com o adaptador. Para chamadas remotas, em **Configurações deste cliente**, salve `contract_id` como o identificador do contrato, sem esquema ou domínio, e `bot_key` no campo secreto. A chave pode incluir o prefixo `Key `. Confira o ambiente associado à chave antes de continuar.

O adaptador usa a chave do bot e o contrato para chamar a BLIP. Nesta versão, preencher `desk_key` ou `builder_bot_id` não muda o destino de envio. A opção de publicação futura e o campo MCP não habilitam novas operações. Nunca coloque segredos em prompts, evidências, relatórios, arquivos de exemplo ou no GitHub.

## 2. Criar dois blocos a partir de um arquivo Figma

**Objetivo do exemplo.** O bloco `welcome` mostra uma instrução. Ao receber “sair”, segue para `fim`. Outra resposta volta a `welcome`. Nenhum bloco envia dados a um serviço externo.

Salve o JSON abaixo como `figma.json`. É uma amostra reduzida da estrutura de um arquivo Figma REST. Para um projeto real, use o JSON autorizado do arquivo com a raiz `document`, os frames e os textos. Uma captura de tela ou URL isolada não serve como arquivo nesta operação.

```json
{
  "document": {
    "id": "0:0",
    "type": "DOCUMENT",
    "children": [
      {
        "id": "0:1",
        "type": "CANVAS",
        "name": "Menu",
        "children": [
          {
            "id": "1:1",
            "type": "FRAME",
            "name": "Entrada",
            "children": [
              {
                "id": "2:1",
                "type": "TEXT",
                "characters": "Olá! Digite sair para encerrar."
              }
            ]
          },
          {
            "id": "1:2",
            "type": "FRAME",
            "name": "Fim",
            "children": [
              {
                "id": "2:2",
                "type": "TEXT",
                "characters": "Até logo!"
              }
            ]
          }
        ]
      }
    ]
  }
}
```

1. Em **Exports e evidências**, selecione `figma.json`, clique em **Enviar e verificar hash** e confira o nome em **Artefato para executar**.
2. Em **Operações do plugin**, selecione **Analisar Figma** (`figma.interpret`), informe `{}` em **Argumentos JSON** e clique em **Executar operação**. Confira o recibo, os textos e os IDs dos frames.
3. Mantenha o arquivo selecionado. Troque para **Gerar Builder com mapeamento Figma explícito** (`figma.generate`). Cole o objeto inteiro abaixo em **Argumentos JSON**. O identificador `1:1` é do frame e `welcome` é o novo ID no Builder.

```json
{
  "mapping": {
    "bots": [
      {
        "id": "main",
        "role": "main",
        "start": "welcome",
        "states": [
          {
            "id": "welcome",
            "figma_node_id": "1:1",
            "transitions": [
              {
                "to": "fim",
                "conditions": [
                  {
                    "comparison": "equals",
                    "values": [
                      "sair"
                    ]
                  }
                ]
              }
            ],
            "fallback": "welcome"
          },
          {
            "id": "fim",
            "figma_node_id": "1:2",
            "terminal": true
          }
        ]
      }
    ]
  }
}
```

4. Execute e confirme `status = succeeded`, a cobertura dos frames e `generated_artifact_id`. O Core cria `generated-flow.json` automaticamente para um único bot. Use **Baixar JSON** na linha cujo hash corresponde a `generated_sha256`. Renomeie a cópia local para `antes.json`.
5. Selecione explicitamente o JSON gerado no lugar do arquivo Figma. Rode **Validar integridade Builder** (`flow.validate`) com `{}`. Espere dois estados, uma raiz e nenhuma saída quebrada. Revise os avisos, inclusive o estado terminal. Importação, aparência e navegação no canal ainda precisam de teste.
6. Para múltiplos bots, prefira compilar a especificação da seção 5 e separar os arquivos. A conversão de vários fluxos Figma não gera automaticamente um download individual por bot. O mapeamento define as transições. O adaptador extrai até 12 textos por estado e não reproduz sozinho eventos, integrações ou desenhos do protótipo.

## 3. Fazer manutenção em um export Builder

Para continuar a demonstração, selecione o artefato do passo anterior. Para manutenção real, exporte a versão atual do Builder, guarde uma cópia intacta em local protegido e trabalhe com outra cópia saneada. Preserve o envelope `flow` e `globalActions` quando existirem. Não use o título visível do bloco como se fosse seu ID.

1. Envie o JSON em **Enviar e verificar hash**. Guarde o SHA-256 do arquivo original e confirme a instalação. O envio de evidência não injeta o arquivo automaticamente na missão do Work 2.
2. Execute **Analisar export Builder** (`reference.analyze`) com `{}`. Leia `static_valid`, contagem de estados, raiz, ações, scripts e rotas dinâmicas. Uma análise bem-sucedida pode descrever um fluxo inválido.
3. Execute **Validar integridade Builder** com `{}` antes de editar. Registre erros e avisos preexistentes. Resolva referências inválidas antes de aceitar uma alteração.
4. Selecione **Editar Builder sem perda de metadados** (`flow.edit`). No exemplo, cole o objeto abaixo. Num fluxo real substitua `welcome` pela chave exata do estado no JSON.

```json
{
  "patches": [
    {
      "state_id": "welcome",
      "field": "$title",
      "value": "Boas-vindas revisadas"
    }
  ]
}
```

5. Confira `changed`, `receipt_id`, `generated_artifact_id` e `generated_sha256`. O nome do novo arquivo pode ser igual ao anterior. Confirme o hash antes de baixar e salve como `depois.json`. Selecione esse novo artefato e execute `flow.validate` novamente.
6. Compare os documentos por valor JSON. O arquivo gerado pode mudar a ordem das chaves ou a indentação. Para o exercício, o teste abaixo deve passar na pasta que contém os dois arquivos.

```python
import json
from pathlib import Path
def ler(nome):
    return json.loads(Path(nome).read_text(encoding="utf-8-sig"))
esperado = ler("antes.json")
esperado["flow"]["welcome"]["$title"] = "Boas-vindas revisadas"
assert ler("depois.json") == esperado, "Outros dados foram alterados"
```

**Limites do editor.** Até 150 alterações por chamada em estados existentes. Os campos permitidos são `$title`, `$position`, `$defaultOutput`, `$conditionOutputs`, `$contentActions`, `$enteringCustomActions`, `$leavingCustomActions` e `$inputSuggestions`. Cada `value` substitui o campo inteiro. Para mudar uma mensagem, copie a lista completa de ações, altere somente o conteúdo e confira os IDs. Omitir itens da lista pode apagá-los. Não use um exemplo de lista vazia para testar em um bot real.

Para criar ou remover blocos, modificar ações globais ou reorganizar subfluxos, edite uma cópia versionada no projeto ou no Builder. Reenvie o resultado para análise. O editor portátil não oferece essas operações estruturais.

## 4. Trabalhar com a Neve no Studio Work 2

Abra o projeto e selecione um snapshot pronto contendo os arquivos relevantes. Confira o caminho e o escopo da missão. Use o seletor de plugins ou comece o objetivo com a menção, seguida de espaço. Exemplo para uma alteração pequena em homologação:

```text
@blip-architect Revise fluxos/atendimento.json e os requisitos em docs/menu.md.
Localize o estado welcome e altere apenas o título para Boas-vindas revisadas.
Preserve IDs, posições, scripts, ações globais, variáveis e saídas.
Inclua um teste que compare o JSON antes e depois, ignorando só o título.
Liste caminhos não validados. Entregue o diff e os testes. Não publique.
```

Revise o plano e o diff do Work 2. Verifique se os testes realmente foram executados e em quais arquivos. Para uma missão de criação, peça primeiro um `solution.json` seguindo a seção 5, incluindo os casos de sucesso, erro e fallback. Depois valide e compile o arquivo.

**Antes de iniciar uma missão, abra a árvore do snapshot e confirme que o arquivo aparece.** A ingestão de projetos ignora arquivos acima de 600.000 bytes ou com alguma linha de mais de 3.000 caracteres. Um JSON minificado ou um script longo dentro de uma string pode ultrapassar esse limite mesmo após indentação. Se o arquivo faltar, use o executor portátil para analisar e editar. Para revisão no Work 2, extraia apenas o trecho saneado e os scripts em arquivos de texto independentes. Não reimporte uma representação fragmentada no Builder.

A menção injeta instruções de domínio no Work 2. O manifesto 1.2.0 tem `tools` vazio. As 13 capacidades ficam no executor portátil e em etapas compatíveis de Especialistas. Uma mensagem do modelo afirmando que “validou” não substitui o recibo. Faça a ponte manualmente, transferindo o JSON revisado entre projeto e executor.

**Fontes do cliente.** Em **Especialistas → Knowledge Engine privado**, ingira requisitos, convenções, contratos de API sem segredos e fluxos de referência saneados. Confira a aprovação e as citações das fontes. A API do Work 2 aceita `specialist_installation_id` junto ao plugin e exige a mesma release. O formulário atual de Work 2 não envia esse campo. Para contexto indispensável, inclua documentos saneados no snapshot e cite seus caminhos. Não presuma que selecionar a instalação em outra tela transfere a base privada.

## 5. Criar sem Figma e testar a jornada

**Pela interface de Especialistas.** O administrador precisa configurar o adaptador de compilação da seção 9. Em **Orquestrar missão e evidências**, substitua o plano de exemplo pelo plano completo abaixo. Clique em **Criar missão tipada**, selecione a execução criada e use **Executar próxima etapa**. Confirme que a etapa terminou e guarde o ID da execução, o `artifact_id` e o hash do pacote.

```json
{
  "steps": [
    {
      "id": "criar",
      "kind": "adapter.blip.compile",
      "input": {
        "document": {
          "schema_version": "1.0",
          "bots": [
            {
              "id": "main",
              "role": "main",
              "start": "welcome",
              "states": [
                {
                  "id": "welcome",
                  "transitions": [
                    {
                      "to": "fim",
                      "conditions": [
                        {
                          "comparison": "equals",
                          "values": [
                            "sair"
                          ]
                        }
                      ]
                    }
                  ],
                  "fallback": "welcome",
                  "messages": [
                    "Olá! Digite sair para encerrar."
                  ]
                },
                {
                  "id": "fim",
                  "terminal": true,
                  "messages": [
                    "Até logo!"
                  ]
                }
              ]
            }
          ]
        }
      }
    }
  ]
}
```

O resultado é um pacote de dados `blip_bundle`. Pela sessão autenticada, use `GET /api/vg/specialists/executions/EXECUCAO/artifacts/ARTEFATO`, substituindo os dois IDs. O fluxo principal está em `content.flows.main`. A área de artefatos dessa missão é separada da lista **Baixar JSON** do executor portátil.

**Pela CLI do pacote independente.** Na raiz do BLIP Architect, com Python 3.11 ou superior, salve somente o objeto de `steps[0].input.document` como `solution.json`. A CLI abaixo pertence ao repositório do plugin. Ela não é um comando da Neve CLI.

```bash
python -m blip_architect.cli compile solution.json --output pacote.zip
python -m zipfile -e pacote.zip saida
python -m blip_architect.cli validate saida/builder/main.json
python -m blip_architect.cli simulate saida/builder/main.json --inputs '["sair"]'
python -m blip_architect.cli simulate saida/builder/main.json --inputs '["outro"]'
python -m blip_architect.cli check-js-syntax depois.json
```

Espere `final_state` igual a `fim` para “sair” e `welcome` para “outro”. Leia também `reason`. Esgotar as entradas pode deixar `terminated` falso mesmo após chegar ao destino esperado. A simulação usa condições simples de entrada com `equals`, `contains` e `exists`. Não executa JavaScript, HTTP ou uma conversa real.

O ZIP inclui um JSON por bot em `builder/`, topologia, instruções manuais e validação. Configure roteador, bots, filas e destinos manualmente na homologação. A checagem opcional de JavaScript exige Node.js no PATH e só verifica a sintaxe. Confira `invalid_count` e `skipped_count`. Teste também a assinatura de `run`, parâmetros, JSON de entrada, retorno e compatibilidade no ambiente BLIP.

## 6. Integrar APIs e simular Desk

**Postman.** Envie a coleção JSON saneada. Execute `postman.catalog` com `{}`. Confira a ordem das requisições. Execute `api.blueprint` com `{"request_index":0}` para a primeira requisição compatível. O gerador espera um comando BLIP em JSON no corpo bruto do Postman. Não converte automaticamente uma API REST arbitrária.

Revise a ação `ProcessHttp` sugerida, URL, método, autenticação, corpo e variáveis de retorno. Vincule `{{config.contractid}}` e `{{resource.botKey}}` no Builder de destino. Os valores salvos em Plugins não criam esses recursos no bot. Defina saídas para resposta vazia, erro HTTP, tempo excedido e JSON inválido. A geração da ação não a insere no fluxo e não chama o endpoint.

**Desk.** Escolha **Sem arquivo**, selecione `desk.simulate` e cole os argumentos abaixo.

```json
{
  "at": "2026-12-14T10:00:00-03:00",
  "timezone": "America/Sao_Paulo",
  "queue": "Comercial",
  "schedule": [
    {
      "day": "monday",
      "start": "09:00",
      "end": "18:00"
    }
  ],
  "agents": [
    {
      "id": "a1",
      "status": "Online",
      "teams": [
        "Comercial"
      ]
    }
  ],
  "closures": []
}
```

O retorno esperado é `available` e `can_handoff = true`. Repita com horário 18h para `closed_schedule`, com a lista de agentes vazia às 10h para `no_agents` e com um intervalo de fechamento cobrindo a data em `closures` para `closed_holiday`. Cada fechamento usa `start` e `end` completos com fuso. A disponibilidade vem dos dados fornecidos. Confirme a fila real, o valor de Team e a transferência com um contato de teste.

## 7. Conectar, gravar um rascunho e recuperar

> Execute esta seção apenas com o bot de homologação identificado, acesso autorizado e cópia externa do rascunho atual. Não teste gravações em produção.

1. Escolha **Sem arquivo** e rode `e2e.connectivity` com `{}`. Confira `builder_draft_readable` e `draft_sha256`. O teste lê o rascunho. Ele não envia mensagens nem confirma que um atendente recebeu o contato.
2. Para leitura pontual, `commands.read` recebe um objeto `command` com o método lógico `get`, destinatário e URI suportados. Use somente os destinos autorizados para o cliente. `commands.write` admite `set` ou `delete` e requer revisão de recurso e aprovação. Não utilize essa operação genérica como atalho para a publicação.
3. Para gravar um rascunho, selecione o JSON Builder final revisado e `publish.stage`, com argumentos `{}`. Verifique cliente, operação, versão, hash do arquivo e argumentos. Clique em **Revisar e solicitar aprovação**. Digite exatamente a confirmação apresentada, por exemplo `AUTORIZAR loja_hml`. A aprovação é de uso único e expira em dez minutos.
4. Guarde o `receipt_id` da gravação, os hashes anterior e posterior e o resultado da releitura. Abra o bot correto no Builder e inspecione o rascunho. Se o resultado for `indeterminate`, confira o estado remoto antes de qualquer repetição.
5. Para desfazer uma gravação confirmada, escolha **Sem arquivo**, `publish.rollback` e `{"source_receipt_id":"ID_DO_RECIBO_DE_STAGE"}`. Revise e autorize novamente. A restauração depende do snapshot e do hash atual. Se outra pessoa alterou o rascunho, preserve as duas versões e resolva o conflito manualmente.

O estágio modifica o rascunho compartilhado. O rollback cobre esse rascunho. A versão ao vivo e os efeitos de APIs externas têm ciclos próprios. O plugin não oferece publicação automática do fluxo principal.

## 8. Checklist antes de publicar no Builder

- [ ] Cliente, bot, canal e versão de origem conferidos. Backup recuperável em local protegido.
- [ ] Diff limitado aos campos solicitados. IDs, posições, saídas e ações globais preservados quando fora do escopo.
- [ ] Raiz única, destinos válidos, avisos de blocos inalcançáveis e transições dinâmicas revisados.
- [ ] Scripts verificados com entradas nula, vazia, válida e múltipla. Ações HTTP exercitadas com sucesso, erro, timeout e corpo inesperado.
- [ ] Jornadas de retorno, abandono, fallback, transferência, fila sem agente e fora do horário testadas em homologação.
- [ ] Reimportação no Builder, atendimento no canal de teste, recibos e plano de recuperação revisados por uma pessoa responsável.

## 9. Configurar o adaptador e diagnosticar falhas

O repositório do plugin contém um serviço Python independente. A importação do manifesto no Van Gogh não inicia esse serviço. O Compose analisado encaminha as variáveis do executor portátil, mas não cria o container BLIP. Confira o que o operador já configurou antes de criar uma segunda instância.

1. Construa a imagem a partir do Dockerfile do BLIP Architect 1.2.0. Execute-a em rede privada acessível pelo Core, com o nome de serviço `blip-adapter` e porta interna 8799. Configure `BLIP_ADAPTER_KEY` com segredo aleatório de pelo menos 32 caracteres. Verifique `GET /health` a partir dessa rede. Espere `status=ok` e versão 1.2.0.
2. No Core, preserve a chave Fernet válida e estável `VG_INTEGRATION_SECRET`. Trocá-la sem migração pode tornar configurações, arquivos e snapshots antigos ilegíveis. Configure `NEVE_PLUGIN_ADAPTER_BLIP_KEY` com o mesmo segredo de transporte do adaptador, separado da chave do bot.
3. Em `NEVE_PLUGIN_ADAPTERS_JSON`, cadastre o objeto abaixo como JSON válido. Use a URL interna real. O exemplo autoriza as operações conhecidas de cálculo e leitura. Não inclua as operações de escrita nessa lista. Restrições de rede e credenciais continuam valendo.

```json
{
  "blip-architect": {
    "url": "http://blip-adapter:8799",
    "secret_env": "NEVE_PLUGIN_ADAPTER_BLIP_KEY",
    "safe_operations": [
      "reference/analyze", "flow/validate", "flow/edit",
      "figma/interpret", "figma/generate", "postman/catalog",
      "api/blueprint", "desk/simulate", "commands/read", "e2e/connectivity"
    ]
  }
}
```

4. Para a missão `adapter.blip.compile`, adicione explicitamente ao ambiente do serviço Core `NEVE_BLIP_ADAPTER_URL` com a mesma origem interna e `NEVE_BLIP_ADAPTER_KEY` com o segredo de transporte. Esses nomes são diferentes dos usados pelo executor portátil. A CLI independente não requer essas variáveis para compilar localmente.
5. Reinicie os serviços afetados. Teste o exemplo Figma antes de fornecer uma chave de bot. Teste cada instalação em separado. O serviço de adaptação recebe a configuração da instalação, portanto mantenha-o em ambiente confiável.

| Sintoma | Como agir |
|---|---|
| `PLUGIN_TOOL_NOT_FOUND` no Work 2 | Execute a capacidade por Especialistas. O identificador da capacidade não é uma ferramenta de `plugin.call`. |
| `PLUGIN_ADAPTER_REGISTRY_INVALID` ou `PLUGIN_ADAPTER_NOT_CONFIGURED` | Confira JSON, slug, serviço e variáveis efetivas dentro do Core. |
| `SPECIALIST_BLIP_ADAPTER_NOT_CONFIGURED` | Confira as duas variáveis da compilação tipada. |
| `PLUGIN_ADAPTER_UNAVAILABLE` | Verifique rede, chave, formato do documento e argumentos. Uma rejeição HTTP 422 do adaptador também pode aparecer assim. |
| Análise pede aprovação mutável | Confira `safe_operations`. O registro usa barras e a seleção usa pontos. |
| JSON enviado mas processamento recusado | Upload portátil de até 20 MiB. Análise de referência e Postman limitam o JSON reserializado a 8 milhões de bytes. Análise de referência aceita até 2.000 estados. A validação e a edição comuns usam até 250. |
| Arquivo ausente no Work 2 | O workspace aceita arquivos de até 600 mil caracteres. Use o executor portátil para exports grandes dentro dos limites da operação. |
| Recibo incompleto na tela | A interface corta a prévia em 18 mil caracteres. Confira o hash e baixe o arquivo gerado. Não reconstrua um export copiando a prévia. |

**Regra de aceite.** Uma análise concluída prova que o analisador respondeu. Um JSON validado comprova apenas as verificações estáticas executadas. A aceitação funcional depende das jornadas reais em homologação.
