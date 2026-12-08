# BLIP Architect × Van Gogh — matriz de compatibilidade (08/12/2026)

Base de evidência: export do código-fonte `Van_Gogh_GitHub_Plugin_Import_Complete_20261208.zip` anteriormente entregue ao operador; repositório público `MAIA332/BLIP_Architect_Independent` na `main`; três JSONs de referência fornecidos pelo usuário; documentação BLIP citada em `knowledge/`. **Esta matriz descreve suporte observado no código, não garante que a instância Coolify implantada possua os mesmos recursos.** O repositório Van Gogh não estava acessível pela conexão GitHub neste exame; testes de integração reais dependem de revisão do deploy.

| Recurso | No Van Gogh analisado | Lacuna e ação necessária |
|---|---|---|
| Importar especialista de repositório GitHub público | Implementado no patch anterior (`/github/preview`, `/github/import`, validação SHA) | Validar deploy/UI no Coolify; nenhuma automação publica release |
| Vincular/sincronizar branch + SHA, assets `knowledge/` | Implementado (`specialist_api.py`, `specialist_runtime.py`) | Revisar permissões GitHub App para privado; reconhecer snapshots e limites |
| Manifesto BLIP Architect 1.1 sem código executável | Suportado, com knowledge `none` e `sources=[]` | A sincronização não instala o serviço Python de compilação |
| Knowledge importada por instalação | Há endpoint `/knowledge/import-repository`, aprovação e recuperação com citações | Aprovar fontes em cada cliente, verificar índices e isolamento |
| Conhecimento declarado no `manifest.json` | **Não suportado**: `checked_bundle` rejeita `sources` e retrieval diferente de `none` com `PLUGIN_KNOWLEDGE_REQUIRES_F3` | F3: evolução de contrato/armazenamento para fontes versionadas, sem quebrar outros plugins |
| Analisar export Builder simples e compilar IR | Adapter externo tem compile/validate/simulate, Core roteia 4 operações | Publicar nova versão do adapter e comprovar compatibilidade Builder no tenant |
| Builder com `{{dynamic}}`, Desk, ações globais e variáveis de contexto | **Parcial**: esta release inclui auditoria estrutural e análises; sem runtime completo | Core: permitir `reference/analyze`, cenários variáveis, preservação lossless e novos testes |
| Enviar export principal >1MB ao adapter | **Bloqueado**: `call_blip_adapter` rejeita JSON serializado maior que 350000 caracteres | P0: artifacts com SHA/ACL + streaming/ID referenciado e verificações de origem; não truncar |
| Upload de JSON grande como fonte de conhecimento | **Bloqueado** por texto extraído máximo 300000 caracteres e limite 6MiB de bytes | Diferenciar `artifact structural` do texto indexável; não indexar segredos |
| Ingestão da coleção Postman com 208 requests | **Não inteira**: importador comum suporta até 120 requests e 64 tools | Adaptador de catálogo de comandos BLIP, aprovações e paginação/seleção por domínio |
| Efeito real dos comandos BLIP via HTTP POST | **Parcial**: Postman genérico classifica `POST` como operação potencialmente mutável | Broker semântico: diferenciar transporte POST de `command.method=get/set/delete`, autorização por tenant |
| Figma REST/MCP e documentação | OAuth Figma REST e planos multi-produto têm caminhos; adapter interpreta JSON de frames | Integração visual fiel e autorização real não estão garantidas; mapear decisões no BLIP |
| `ExecuteScript` / `ExecuteScriptV2` | Não há emulação do runtime BLIP; nova CLI faz `node --check` estático | Sandbox ES5/limites da BLIP ou execução no tenant; nunca executar scripts brutos no Core |
| Desk / filas / horários / feriados | Nova auditoria reconhece ações e aponta condições a validar | Broker Desk, fixtures de calendário, disponibilidade, status, handoff e regressão E2E |
| Publicação automática e rollback no tenant BLIP | **Não implementado**; Builder exige importação/publicação manual | Planejar com aprovação por tenant, snapshot, dry-run, auditoria e rollback |
| Benchmark P5 e evidências | Van Gogh tem suíte estática e tabelas de avaliações e artefatos | Métricas semânticas e verificação Builder real por operação e por tenant |

## Plano de implantação por prioridade

**P0 — Compatibilidade sem perda:** criar artefato referenciado, `artifact_id`/SHA-256 com ACL owner/client/installation, uploads de vários MB, parsing protegido; estender broker para `reference/analyze` e `postman/catalog`. Não materializar conteúdo sensível nos logs nem na base sem aprovação.

**P1 — BLIP Command Broker:** distinguir transporte `POST /commands` do método lógico, autorização por operação e tenant, segredos em cofre e allowlist de domínio; rascunhos de operações de mutação desativados por padrão; quotas/retries e idempotência.

**P2 — Compiler Builder v2:** transições por variável, operadores contextuais, GlobalActions, Scripts e metadados do Builder preservados em representação tipada; round-trip sem reformatar configurações desconhecidas; validação do JSON importado num tenant autorizado.

**P3 — Fluxos multi-bot/humanos:** fluxos de roteador, principal, exceções, Desk, calendário, distribuição por equipe, sessão, LGPD; testes de golden journeys e observabilidade sem PII.

**P4 — Figma + Postman + Work 2:** referências vinculadas ao commit/snapshot, diffs auditáveis, revisão da arquitetura antes de gerar; preview de tela/ações; isolamento de credenciais de cada cliente.

**P5 — Evaluations:** regressões E2E no Builder de homologação aprovado, métricas por tipo de falha, aceite de deployment e rollback. Não usar o cliente de produção como ambiente de experimentação.

## Critérios de aceite operacionais

1. Importar ambos os exports sem falsos `STATE_TARGET_MISSING` quando `stateId={{...}}`; referências literais inexistentes ainda precisam falhar.
2. Não executar scripts, requests Postman, ações BLIP ou Publicar durante validação/importação.
3. Rejeitar tokens literais e testar que nenhuma chave, PII ou texto de cliente aparece em relatórios/logs.
4. Suportar export de 1+MiB por referência de artefato e registrar SHA-256/versão de origem; nenhum corte silencioso.
5. Rodar testes de fila/horário/feriado e fallback com fixtures anônimas e revisão de atendentes.
6. Confirmar aceitação dos JSONs exportados pelo Builder destino e rollback de release.

**Referências oficiais:** https://docs.blip.ai/ , https://help.blip.ai/hc/pt-br/articles/4474433224087-Como-importar-o-fluxo-de-um-bot-no-Builder e https://help.blip.ai/hc/pt-br/articles/4474381608471-Como-configurar-o-Atendimento-Humano-Desk-no-Builder . A Community exige autenticação em algumas páginas; usar somente conteúdo acessível e verificado.
