# BLIP Architect v1.1 — especialista independente para Van Gogh / NEVE

**Repositório público:** https://github.com/MAIA332/BLIP_Architect_Independent

Plataforma para especificar, inspecionar, validar estaticamente e empacotar fluxos BLIP Builder, com atenção a roteamento multi-bot, atendimento humano, contextos/variáveis, API de comandos, Figma e publicação controlada. O plugin **não** é um publicador automático de bots. A aceitação final exige importação e execução no Builder de um tenant autorizado.

## Novidades v1.1 — referências BLIP e arquivos reais

- **Auditoria de exports Builder grandes:** `analyze_builder_reference` lê envelopes `flow`/`globalActions`, conta ações e condições, reconhece destinos dinâmicos `{{...}}` como dependências de contexto, sinaliza HTTP mutável e credenciais literais. **Não** devolve textos, scripts, telefones ou valores de autenticação.
- **Validação estática realista:** `validate_builder` deixou de acusar `EDGE_TARGET_MISSING` para destinos dinâmicos bem formados. Referências literais inexistentes continuam sendo erros. Simulação sem contexto não infere ramificações: devolve `context_conditions_not_simulated`.
- **Catálogo Postman seguro:** distingue o transporte HTTP `POST /commands` do `method` lógico `get`, `set` ou `delete`. Inventário com categoria, operação, URI sem query, efeitos e contagem de credenciais literais, sem fazer requests.
- **JS estático opcional (CLI):** `node --check` sobre `ExecuteScript`/`ExecuteScriptV2` não executa código; **não** certifica compatibilidade ES5 nem semântica BLIP.
- **Knowledge base curada:** novos documentos `knowledge/blip-*.md` trazem documentação oficial e padrões estruturais anônimos. Os três JSONs originais de cliente **não** estão incluídos neste repositório público.
- **Matriz de suporte:** `docs/VAN_GOGH_COMPATIBILITY_20261208.md` detalha limites reais do código do Core e backlog P0–P5.

## Como usar localmente

```bash
python -m pip install -e '.[server,tests]'
pytest -q

# Gerar pacote de uma especificação IR, com 1 JSON por bot
blip-architect compile examples/solution.json --output solution-builder.zip

# Inspecionar export do Builder sem executar JS/HTTP ou publicar
blip-architect analyze-reference /caminho/para/fluxo.json --output relatorio.json
blip-architect validate /caminho/para/fluxo.json
blip-architect check-js-syntax /caminho/para/fluxo.json --output sintaxe.json

# Catalogar collection Postman; nunca envia requests nem inclui tokens
blip-architect catalog-postman /caminho/para/collection.json --output catalogo-sanitizado.json

# Simular somente cenários suportados do grafo compilado; sem efeitos colaterais
blip-architect simulate examples/builder-reference.json --inputs '["menu"]'
```

Use fluxos compilados em `builder/*.json` para simulação normal. O exemplo com destinos dinâmicos deve retornar `context_conditions_not_simulated` até que haja um fixture de contexto. Para fluxos dependentes de variáveis, o retorno `context_conditions_not_simulated` ou `dynamic_target_requires_binding` **não** representa aprovação.

## Serviço independente — integração com Core

Configure no Coolify `BLIP_ADAPTER_KEY` (mínimo 32 caracteres aleatórios), rede privada e URL TLS quando fora de rede interna. O serviço `blip_architect.server:app` disponibiliza:

| Rota | Operação |
|---|---|
| `GET /health` | healthcheck |
| `POST /v1/compile` | compila IR tipado em Builder e valida |
| `POST /v1/validate` | valida referências/estrutura de export |
| `POST /v1/simulate` | simula condições `input` suportadas, sem efeitos |
| `POST /v1/figma/interpret` | extrai evidências semânticas de Figma REST |
| `POST /v1/reference/analyze` | **novo:** inventário estático de export Builder |
| `POST /v1/postman/catalog` | **novo:** inventário Postman sanitizado |

Todas as rotas `POST` exigem `Authorization: Bearer <BLIP_ADAPTER_KEY>`. Nunca exponha o serviço à Internet sem autenticação adicional de rede, TLS, rate-limit e limites de upload na borda.

**Importante:** o snapshot do Van Gogh analisado só encaminha `compile`, `validate`, `simulate` e `figma/interpret`, com limite de 350.000 caracteres por documento. Para usar as **duas novas rotas** e exports grandes pela interface, implemente no Core um contrato com artifact IDs/sha256, ACL por cliente, worker assíncrono e endpoint de relatório — conforme `docs/VAN_GOGH_COMPATIBILITY_20261208.md`. Não tente enviar o arquivo de 1+ MiB pela rota atual; não faça truncamento silencioso.

## Instalar como plugin no Van Gogh

1. Acesse **Studio → Plugins → Criar especialidade → Importar do GitHub**; informe `https://github.com/MAIA332/BLIP_Architect_Independent`, branch `main`, repositório público.
2. Valide manifesto/commit e importe como rascunho. ID esperado: `blip-architect`. Para plugin existente, use **Specialist Runtime → Origem GitHub → Vincular → Sincronizar**, evitando duplicação.
3. Revise a release e publique sem segredos; instale-a por cliente (`client_key`). A sincronização de arquivos `.py` **não** implanta o serviço do adaptador.
4. Sincronize os documentos `knowledge/` e importe-os pela ação de conhecimento do Specialist Runtime para cada instalação; revise e aprove as fontes para habilitar recuperação com citações.
5. Implante o adaptador isolado no Coolify e configure `NEVE_BLIP_ADAPTER_URL` / `NEVE_BLIP_ADAPTER_KEY` no Core. Não copie a chave para prompts ou GitHub.
6. Antes de publicar bots, revise o esquema gerado, importe em tenant BLIP autorizado, valide APIs/segredos, filas/handoff e execute casos reais de regressão.

**Limite de contrato do Van Gogh:** o manifesto intencionalmente conserva `knowledge.retrieval.mode=none` e `knowledge.sources=[]`, porque `checked_bundle` do Core analisado rejeita fontes declaradas (`PLUGIN_KNOWLEDGE_REQUIRES_F3`). Isso **não impede** importar o conteúdo de `knowledge/` por instalação via API dedicada; não altere essas propriedades até implantar suporte F3.

## Segurança / dados sensíveis

Os três arquivos de referência fornecidos pelo usuário devem permanecer **fora do GitHub público**. Um deles contém valores literais de autorização e os dois fluxos contêm dados de operações. Revogue credenciais expostas caso estejam ativas, exclua-as dos artefatos de exemplo, utilize cofre por cliente e aprovação para operações externas. Os testes do repositório usam exclusivamente fixtures sintéticas.

## Estrutura

- `blip_architect/builder.py` — compilador IR, validador estático, import e simulador sem efeitos.
- `blip_architect/reference.py` — auditoria estática de Builder JSON.
- `blip_architect/postman_catalog.py` — leitura sanitizada do Postman v2.1.
- `blip_architect/js_static.py` — análise sintática local sem execução.
- `blip_architect/server.py`, `cli.py` — API/CLI.
- `knowledge/`, `blueprints/`, `schemas/`, `evaluations/`, `workflows/` — assets importáveis.
- `docs/VAN_GOGH_COMPATIBILITY_20261208.md` — critérios e prioridades para evoluir Van Gogh.

## Referências

- BLIP Docs: https://docs.blip.ai/
- BLIP Help: https://help.blip.ai/hc/pt-br
- Importar fluxo Builder: https://help.blip.ai/hc/pt-br/articles/4474433224087-Como-importar-o-fluxo-de-um-bot-no-Builder
- Executar Script: https://help.blip.ai/hc/pt-br/articles/4474389817623-A%C3%A7%C3%A3o-Executar-script
- Atendimento humano: https://help.blip.ai/hc/pt-br/articles/4474381608471-Como-configurar-o-Atendimento-Humano-Desk-no-Builder
- Community: https://community.blip.ai/ (pode exigir autenticação; conteúdo não extraído sem acesso)
