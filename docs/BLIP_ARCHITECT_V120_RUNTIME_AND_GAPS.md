# BLIP Architect Independent 1.2 — Implementação e matriz de compatibilidade

**Objetivo:** plugin especializado BLIP Builder para o executor agnóstico Van Gogh, por cliente, com edição e validação de fluxos, comandos BLIP, dados Figma, testes e operações externas controladas. **Data:** 2026-12-08.

## O que foi implementado

| Pedido | Estado local | Evidência / observação |
|---|---|---|
| Duas análises na interface | **Implementado no código** | `reference.analyze` e `postman.catalog` aparecem como capacidades do manifesto na área genérica de execução; deploy UI pendente |
| Exports acima de 1 MB | **Implementado no código** | upload/export 20 MiB por instalação, hashes SHA-256, retorno por referência, Core + Next; ingress Cloud/Coolify pendente |
| Broker BLIP | **Implementado para subconjunto auditado** | `commands.read/write`: `POST /commands`, `to` allowlisted, operação lógica `get/set/delete`; host por contract_id; sem scripts Postman arbitrários |
| Aprovações por cliente | **Implementado no Core** | hash de argumentos + artefato + configuração + release, modalidade humana explícita, expiração 10min/uso único, registro/lock de escrita por instalação |
| Compilação/edição fiel | **Parcial** | edição Builder sem perda de campos não tocados + validação; compilador IR avançado não interpreta 100% das ações do Builder nem exporta protótipos Figma pixel-perfect |
| Desk, filas e horários | **Simulação offline** | fixtures determinísticos com `ZoneInfo`, turnos, períodos de fechamento e status de agentes; nada de atendimento real/transferência no canal |
| Figma/API | **Parcial** | leitura de JSON REST + geração por mapeamento explícito e blueprint de comando Postman; MCP Figma em runtime falta |
| Publicação, E2E e rollback | **Parcial e protegida** | snapshot, stage de rascunho com read-back, rollback condicionado por hash e aprovação; publicação live e conversa E2E real BLOQUEADAS até homologação |
| Multi tenant | **Implementado no código do host** | campos declarativos por instalação (contract_id, bot_key, desk_key, timezone etc.), Fernet; Postgres real ainda não exercitado |

A instalação da release, a importação GitHub e a implantação do adaptador são passos distintos. O Van Gogh importa arquivos declarativos, enquanto `blip_architect/*.py` é implantado isoladamente (Docker). Não configure tokens do cliente no manifesto, prompts, código, Postman ou GitHub.

## API independente do adaptador

```
GET  /health
POST /v1/compile
POST /v1/validate
POST /v1/simulate
POST /v1/figma/interpret
POST /v1/reference/analyze
POST /v1/postman/catalog
POST /v1/portable/execute
```

As chamadas POST exigem `Authorization: Bearer <BLIP_ADAPTER_KEY>` (chave do host que autentica Core → adapter). O arquivo transferido para `/v1/portable/execute` pode ser um Builder, Postman ou Figma REST JSON. O adaptador não executa scripts embutidos. Segredos do BLIP chegam somente do storage de configurações por tenant do Core.

### Declaração das configurações de cliente

`manifest.json` v1.2.0 declara `configuration[]` com: `contract_id`, `bot_key` secreto, `desk_key` secreto, `builder_bot_id`, `timezone`, `figma_file_key`, `figma_mcp_connection_id` (reservado; broker não implementado), `allow_live_subflow_publish` (reservado; sem capacidade live). Nenhum valor de cliente é incluído no manifesto.

As 13 capacidades declaradas permitem análise, catalogação, transformação declarativa de Postman em ação, validação/edição, simulação, geração e execução controlada. `commands.write`, `publish.stage` e `publish.rollback` exigem aprovação. O Core valida os efeitos de forma independente.

### Exemplo de Desk offline

```json
{"at":"2026-12-08T10:00:00-03:00","timezone":"America/Sao_Paulo","queue":"Atendimento","schedule":[{"day":"tuesday","start":"09:00","end":"18:00"}],"agents":[{"id":"operador-1","status":"Online","teams":["Atendimento"]}],"closures":[]}
```

Saída: disponibilidade baseada **somente nos fixtures**. Não representa estado atual da fila ou dos tickets Desk. Testes de feriados, fora de horário, turnos atravessando meia-noite e ausência de agente devem anteceder uso comercial.

### Publicação responsável

`publish.stage` usa a operação documentada `SET /buckets/blip_portal:builder_working_flow` no **rascunho**, cria snapshot prévio, confirma read-back e expõe recibo sem revelar o snapshot ao frontend. `publish.rollback` recebe `source_receipt_id` validado pelo Core e verifica que o rascunho remoto ainda coincide com o hash da etapa de gravação. **Não** é rollback de versões publicadas em canais ativos.

O endpoint oficial para promover automaticamente o **bot principal** do rascunho para o ar não foi homologado. Portanto, não há capacidade `publish.live` no manifesto: o dispatcher rejeita essa chamada. A API de **subfluxos** é separada e não pode ser considerada substituta. A publicação live requer homologação específica, recibos e testes reais, inclusive reverter uma implantação publicada; nenhuma mutação live foi realizada nesta entrega.

### Figma MCP e REST

- Dados de `GET /v1/files/{file_key}` (REST) podem ser enviados como JSON e submetidos a `figma.interpret` / `figma.generate`.
- `figma.generate` **requer mapeamento explícito** entre componentes/nós e destinos Builder; não infere regras comerciais, valores de APIs ou navegação a partir de pixels.
- **MCP Figma** não foi conectado nesta versão: para implementar, o Core precisa de connection broker por tenant, consentimento OAuth, registro de ferramentas MCP aprovadas, controle de egress/ACL e logs de operações. O campo no manifesto é declarativo, não uma conexão operacional.

## Evidências e cuidados com fontes de referência

- Exports enviados: bot principal com **154** estados (~1,09 MB) e bot de atendimento humano com **59** estados (~0,27 MB). A validação de estrutura estática foi executada. Isto **não** comprova que os scripts JavaScript e ações HTTP funcionem em um tenant BLIP real.
- Coleção Postman: **208 operações** catalogadas; credenciais preenchidas nos exemplos enviados exigem remoção e rotação. Trate JSONs de cliente como material confidencial; não copie para este repositório público.
- `tests/` utiliza **exclusivamente fixtures sintéticas**. Evita simulações em tenant real sem autorização.

## Próximos incrementos necessários

**P0:** executar мигração/Next build/adapter em rede Coolify, testes de integração com PostgreSQL real e fluxos >1MiB; implementar quotas por tenant, rate limiting, captura de erros por etapa e reporte paginado. **P1:** broker MCP Figma/OAuth REST separados, teste offline de variações de Builder/Desk, validador semântico de ações globais e scripts ES5/Script2. **P2:** validar interface de publicação do Builder principal com BLIP (conta autorizada), teste ponta a ponta com contatos sintéticos em canal controlado, políticas de rollback de versão publicada. **P3:** endurecimento de escala: job queue, object storage, diffs visuais de Figma, revisão humana de integridade, replay/diff de fluxo Builder, métricas por tenant e regressões golden cases.

## Referências

- https://docs.blip.ai/
- https://help.blip.ai/hc/pt-br
- https://community.blip.ai/feed (conteúdo comunitário não representa contrato oficial)
- https://help.blip.ai/hc/pt-br/articles/4474433224087-Como-importar-o-fluxo-de-um-bot-no-Builder
- https://help.blip.ai/hc/pt-br/articles/4403547742743-Como-configurar-hor%C3%A1rio-de-atendimento-e-feriados
- https://developers.figma.com/docs/rest-api/scopes/
