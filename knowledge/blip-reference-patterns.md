# Padrões de referência BLIP (extração estrutural, sem dados de cliente)

Origem: dois exports Builder fornecidos para auditoria, analisados localmente em 2026-12-08. **Nenhum export bruto, texto de conversa, script, chave, número de telefone, CNPJ ou endereço de serviço de cliente foi incorporado.** Os resumos abaixo são apenas sinais técnicos genéricos, não novos requisitos de negócio.

- Bot principal de referência: 154 estados; ações de texto, variáveis, HTTP, scripts, eventos, redirecionamento, menus, agente/Desk e consulta de base de conhecimento. Presença de rotas dinâmicas e estados que dependem de variáveis de contexto.
- Bot de atendimento humano: 59 estados; validação de horários/feriados e de disponibilidade de atendentes/filas; `ForwardToDesk`, comandos de Desk, scripts, callbacks e retorno/encerramento.
- Áreas com maior risco: scripts que calculam destinos de navegação, decisões com horários e calendários, segurança/LGPD, operações HTTP com dados de contato, reconciliação entre filas e bots, permissões, integração de IA e acesso a variáveis dinâmicas.
- Uma análise estática considera um destino dinâmico conhecido sintaticamente, mas **não** prova que ele resolve para um estado existente em todas as sessões. É obrigatório criar cenários determinísticos com variáveis e mensagens de teste; quando impossível, registrar bloqueio de homologação.
- Scripts e chamadas de rede devem ser executados somente pelo BLIP Builder em ambiente de testes autorizado, com aprovação das operações externas, e nunca pela indexação de conhecimento do Van Gogh.

Checklist recomendado: validar esquema; enumerar ações e comparações; confirmar referências dinâmicas; verificar scripts sintaticamente; testar fallback e rotas de exceção; revisar fila/horário/feriado; testar API com mocks; importar no Builder de destino; validar em tenant; revisar observabilidade e rollback.
