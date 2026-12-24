# BLIP Architect 4.3.0 · homologação local

Aplique o diferencial na raiz do plugin 4.2.0. Use o Work2 com suporte a referências pareadas. Publique a versão do plugin e selecione-a no cliente. Missões antigas ficam na versão fixada. Preserve o desenho original para recuperar decisões compatíveis.

## Autonomia 4.3
A compilação reaplica a página e as decisões fixadas. Expressões de saudação de uma referência são lidas como dados. Um vocabulário compatível orienta correspondência literal normalizada. A técnica é uma aproximação, não reproduz toda a expressão do exemplo. Uma origem HTTP de sessão exige retorno de erro e evidência da referência. Confira esses vínculos em exports[].inferred.

Os nomes de recursos HTTP gerados para URLs e autenticação ficam em deployment_required. Configure os valores no ambiente de destino antes de ativar. O PR não autoriza publicação no Builder. execution_stops agrupa as interrupções com contagem, causa e trecho de caminho. A validação continua exigindo cobertura integral e nenhuma falha bloqueante. Sem evidência de eventos, agentes, filas ou regras comerciais, a IA pode resumir a dúvida, mas a compilação não simula uma decisão de negócio ausente.

## Referência e validação

Em Referência técnica do cliente, selecione a documentação de API e, como exemplo, um export Builder com objeto flow. Remova segredos e dados pessoais de ambos antes do envio. Confira o deslocamento do horário local em minutos. Salve a revisão conjunta. Abra uma missão nova e peça a validação sem publicação. A referência anterior continua disponível para missões fixadas. Vincular apenas uma nova documentação cria uma revisão sem o exemplo.

O export fornece evidências estruturais. O plugin procura correspondência de mensagens, condições e gravação no contato, origens de campos, variáveis e guardas de chamadas. O código do exemplo não é executado. As regras são parciais e dependem de rótulos e padrões reconhecíveis. Horários são janelas semanais de deslocamento fixo, com abertura inclusiva e fechamento exclusivo. Feriados e mudanças sazonais exigem validação própria. Os exemplos literais de saudação não substituem um classificador.

No Beholder, consulte exports[].inferred para os vínculos, quality[].journeys para os caminhos, errors para achados individuais e issue_groups para os índices por tema. O mecanismo parte da entrada, usa respostas sintéticas dos contratos e limita a exploração a 320 cenários por documento. Uma chegada ao final pode representar erro de negócio. Resultados em espera, transferência incompleta, agentes ausentes e variáveis sem origem precisam de investigação. O agrupamento não aprova nada. Com bloqueios, o plugin entrega diagnóstico e preserva a restrição de exportação. Sem bloqueios, homologue o JSON em ambiente isolado antes de liberar. Não há publicação automática.

## Procedimentos complementares

1. Vincule o desenho e o PDF textual ou a coleção Postman com exemplos de resposta à mesma instalação. Escolha a página e faça a revisão. A recuperação de decisões exige a mesma instalação e versão da fonte.
2. Peça ao Work2 que valide a jornada a partir da entrada sem contexto artificial, sem publicar. Confira os bloqueios por ID na revisão. No Beholder abra plugin.mapping e examine quality, exports, integrations e gate.
3. Resolva a primeira interrupção antes de analisar a cobertura restante. Uma falha inicial pode impedir centenas de blocos de serem exercitados. Uma sugestão aceita no desenho não substitui uma condição ausente.
4. Para comparar versões use graph.compare com o candidato como artefato e o original autorizado como comparison_artifact_id. Fora do Studio use `python benchmark4.py humano.json candidato1.json candidato2.json`. Compare os escopos antes de interpretar as métricas. Mensagens iguais usam normalização de espaços e caixa. Cartões ricos são contabilizados à parte.
5. Para auditar um original use flow.edit com `{"action":"diagnose"}`. A lista é conservadora e pode incluir variáveis externas legítimas. A auditoria é um documento de diagnóstico. Para editar use replace, set_text, redirect ou batch. Guarde o original. A operação graph.compare com action rollback exige expected_sha256 do atual e restore_sha256 da comparação, hashes do JSON canônico do plugin. Produz outra cópia local. Nunca altera o bot remoto.

## Implementação e limites

- P0 e P2. Classificação por slots, opções explícitas, rótulos e conexões. Respostas conectadas ao menu deixam de ser enviadas como falas do bot. Uma hipótese baseada na repetição de slots precisa de confirmação. O compilador gera select e valida destinos. A classificação é determinística, complementada pela revisão de IA do host. Ainda não há geração integral de WhatsApp Flows, mídias, agentes ou indicadores de digitação.
- P1. O analisador intersecta definições de variáveis em cada junção. Registra usos sem definição garantida e recursos externos. O modelo de dependências é conservador, sem inferência geral de tipo, duração de sessão ou escopo de scripts arbitrários.
- P3. Os caminhos vazios de conectores, rótulos e opções são contraídos. O mapa nodes preserva os IDs originais. A disposição é por profundidade. Barras com decisões ficam como roteadores. Possíveis ciclos exigem verificação.
- P4. Os scripts gerados para serialização e interpretação de respostas são exercitados em contexto QuickJS limitado por memória e tempo. A rede continua simulada. Datas e enums vêm do contrato. Provar o contrato isolado não prova que o usuário forneceu seus parâmetros. Objetos aninhados, respostas sem exemplos e regras externas podem exigir trabalho adicional.
- P5. A comparação extrai sequências de ações e diferenças de entrada e ramificações em mensagens únicas alinhadas. Não transfere código, dados ou credenciais. O perfil é calculado sob demanda. Não existe treinamento contínuo ou transferência automática de regras entre instalações.
- P6. A simulação estrita começa com uma saudação e explora entradas literais com contexto vazio. Limites de 96 trajetórias e 256 passos por trajetória. Scripts usam uma instância isolada por chamada. Destinos dinâmicos, filas e HTTP sem dados de execução podem bloquear. O simulador não reproduz integralmente o runtime do tenant.
- P7. Diferenças, impacto, hashes, regressão estática de novas variáveis ausentes, marcadores e ciclos. Alterações de manutenção são cópias para revisão. Validar estruturalmente uma cópia não certifica todos os caminhos.
- P8. Na compilação integral revisada, quality.v1 exige ao menos um fim explícito alcançado, execução de todos os estados exceto fallback e ausência de achados. A cobertura mede estados, não todas as combinações de condições. O relatório de diagnóstico fica disponível quando há bloqueios. O caminho de desenho simplificado, edições e exportações avulsas têm verificações próprias e não recebem essa certificação. Ainda não há limiar automático de 95% de fidelidade nem certificação de todas as jornadas críticas.

## Vínculos declarativos opcionais

Quando o cliente já possui uma referência JSON, pode incluir x-journey na raiz junto dos contratos. As chaves são IDs do desenho e evidence deve coincidir exatamente com characters da revisão atual. Exemplo genérico para uma entrada e a decisão seguinte.

```json
{"x-journey":{
 "1:2":{"evidence":"Resposta","speaker":"user","capture":"answer","event":"Resposta recebida"},
 "1:3":{"evidence":"Confirmou?","branch":"answer"}
}}
```

capture cria SetVariable na saída de um bloco que espera entrada. branch usa os valores literais das saídas existentes. event registra TrackEvent sem conteúdo pessoal. speaker aceita bot ou user. O formato não executa código. O host mantém uma referência ativa por instalação. Não substitua um PDF por um JSON sem preservar os contratos. Esse mecanismo não supre por si só regras de horários, agentes ou autenticação.

## Verificação local

Com o ambiente de desenvolvimento instalado, execute `python -m pytest -q`. O teste de uma regra com dois destinos verifica captura, tracking e ambas as saídas. Entradas ambíguas não devem ser certificadas. Faça importação em ambiente de homologação separado antes de qualquer uso real.

## Reutilização entre clientes

O contrato e o export são específicos da instalação. Caminhos HTTP concorrem apenas com o mesmo método e caminho completo. Em caso de múltiplas origens, as projeções ficam pendentes. Uma captura só é reutilizada quando a variável possui origem inequívoca no input. Perguntas de cardinalidade dependem de um único campo de coleção compatível. As heurísticas de idioma, calendário e formato regional não cobrem todas as línguas e convenções.

Para menus, configure communication.fields com os nomes reais de preferência em ordem de prioridade, communication.output com o nome da variável esperada pelo bot e communication.section com o título da seção. Os padrões são enabled, menuMessage e Preferências. Revise esses campos ao migrar modelos antigos. Os scripts já importados permanecem intactos.
