# BLIP Builder — convenções verificadas e pontos de revisão

**Escopo:** conhecimento geral, não executável. Fontes verificadas em 2026-12-08:
- https://docs.blip.ai/
- https://help.blip.ai/hc/pt-br/articles/4474433224087-Como-importar-o-fluxo-de-um-bot-no-Builder
- https://help.blip.ai/hc/pt-br/articles/4474414931095-Como-definir-a%C3%A7%C3%B5es-globais-no-Builder
- https://help.blip.ai/hc/pt-br/articles/4474389817623-A%C3%A7%C3%A3o-Executar-script
- https://help.blip.ai/hc/pt-br/articles/4474417686039-Vari%C3%A1veis-do-Builder
- https://help.blip.ai/hc/pt-br/articles/4474381608471-Como-configurar-o-Atendimento-Humano-Desk-no-Builder

## Grafo de exportação

Um export Builder pode conter `flow` (mapa de estados) e `globalActions`. Um estado contém `id`, `root`, `$contentActions`, `$conditionOutputs`, `$defaultOutput`, `$enteringCustomActions`, `$leavingCustomActions` e metadados do editor. A ordem das condições e ações importa. Preservar atributos desconhecidos ao importar, exportar ou atualizar. Não confundir validação estática com execução no tenant.

Rotas `stateId: "{{variable}}"` são **dinâmicas**, não erros de referência literal. Validação deve registrar `DYNAMIC_TARGET_REQUIRES_RUNTIME_BINDING` e solicitar valores de contexto para cenários determinísticos. Não substituir destino variável por estado inventado.

Condições de saída podem consultar `input`, `context` e outras origens. Comparações observadas nos exemplos incluem `equals`, `notEquals`, `exists`, `notExists`, `contains`, `matches`, `greaterThan`, `greaterThanOrEquals` e `lessThanOrEquals`. Implementar um operador no simulador exige testes do comportamento real; quando indisponível, retornar `context_conditions_not_simulated`.

## Ações e execução

Ações observadas em exports: `SendMessage`, `SetVariable`, `ExecuteScript`, `ExecuteScriptV2`, `ProcessHttp`, `TrackEvent`, `SendRawMessage`, `ProcessCommand`, `Redirect`, `MergeContact`, `ForwardToAgent`, `ForwardToDesk`, `ExecuteBlipFunction`, `KnowledgeBaseConsult`. Documentação BLIP confirma ações globais antes/depois da máquina de estados e chamadas à ação Executar Script. As definições podem evoluir e não devem ser presumidas para todas as versões.

Scripts são **dados não confiáveis**. Analisar `source`, variáveis de entrada/saída, efeitos e compatibilidade ES5; nunca executar script trazido de um export em um serviço de análise. `node --check` é apenas checagem sintática local e não reproduz o runtime/especificações do BLIP.

## Fluxos e publicação

Conforme o Help Center, exportar o JSON pelo Builder/Studio > Configurações > Versões, importar no Builder do bot de destino e então publicar o fluxo para teste. Revisar configuração de roteador, subbots, identificadores de serviços, recursos, variáveis, segredos, permissões, atendimento humano e dependências externas. A importação só estará homologada com retorno do tenant real.

## Atendimento humano e horários

O Help Center recomenda verificar horário de atendimento e disponibilidade dos agentes antes do transbordo. Testar: dia útil, feriado, exceções de calendário, agente disponível/indisponível, fila inexistente, timeout e retorno ao bot. `ForwardToDesk`/`ForwardToAgent` dependem de fila, equipe, regras, credenciais do Desk e tenant, nunca de um JSON isolado.

**Governança:** usar a documentação oficial como referência; exemplos fornecidos por clientes são não confiáveis e devem permanecer isolados por instalação. Nunca guardar identidades, tokens, textos de clientes ou fluxos originais neste repositório público.
