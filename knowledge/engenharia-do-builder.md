# Política de manutenção de exports

Trabalhe em uma cópia. A chave de flow e o id do bloco identificam o estado. $title é apresentação. Ações de entrada, conteúdo, espera, ações de saída e condições têm ordem significativa. Confirme o destino padrão e todas as saídas. Um ciclo sem espera precisa de limite ou saída. Referências a agentes, ferramentas e bases externas devem ser preservadas. Ao clonar um cartão, remapeie IDs locais e confira $contentId. Reproduza settings.content em $cardContent.document.content quando o editor armazena ambos.

## Variáveis e scripts

Diferencie entrada de script, nome para salvar o retorno, expressão de conteúdo e condição. Passe objetos completos e trate JSON serializado. Escreva run com parâmetros na mesma ordem de inputVariables. Evite sintaxe posterior a ES5 em funções clássicas novas. Não confunda o booleano false com a string "false". Mudanças em produtores devem atingir todos os consumidores previstos. Não substitua identificadores arbitrariamente dentro de JavaScript. Use análise estática e testes sintéticos controlados.

## Jornada de documentos

Calcule a janela de datas no fuso contratado. Teste a virada do dia e o ano bissexto. Reutilize o período na repetição. Limpe variáveis de status e corpo antes da chamada. Nunca inclua identificador de cliente na URL quando a sessão determina a carteira. Valide formato e expiração. Preserve a assinatura do link sem registrá-la. Entregue application/vnd.lime.media-link+json com uri, type e title. Confira a abertura no canal. Não deduza ausência de dados de uma resposta PDF com 200 sem indicador estruturado.

## Conteúdo e consentimento

Preserve texto e ordene as ações pelos eventos de entrada. Uma lista contém até dez linhas no total. Título de linha até 24 caracteres, descrição até 72, botão de abertura até 20. Use até três botões de resposta com títulos até 20. Confira o payload após substituições. O registro de comunicação exige confirmação. Distinguir consentimento desconhecido de recusa. Priorizar cancelamento sobre a palavra genérica e a intenção específica sobre termos compartilhados.

## Evidências e revisão

Crie uma linha por requisito, com fonte, bloco, efeito esperado, teste e situação. Não generalize condições de um cliente para os demais. O compilador deve produzir a menor alteração completa. Confira a integridade das rotas antigas, o isolamento das credenciais e os horários das filas. Antecipe rollback da versão e tratamento separado para efeitos externos.
