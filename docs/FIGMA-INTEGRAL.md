## Criar um fluxo do zero com um arquivo ou várias páginas

A versão 2.2.1 mantém a geração por mapeamento explícito de 2.1.3 e acrescenta planejamento e compilação integral na capacidade figma.generate. A lógica de estados, bots, JavaScript, Desk e integrações está neste plugin.

### Preparação

1. Atualize o host e a migração de tarefas de fonte. Sobre a raiz do plugin 2.2.0, aplique o diferencial e publique o commit no repositório independente. Sincronize a origem preservando as ferramentas locais. Atualize o catálogo Postman antes de publicar a versão. Confira a instalação automática do adaptador e das dependências, publique 2.2.1, ative Work e instale a versão no cliente. A nova release permite até 96 chamadas de ferramentas por missão. Acesso externo do adaptador continua separado e precisa de revisão para o novo código quando aplicável.
2. Conecte o Figma REST nessa instalação. Em Workspaces → GitHub Apps, confira o acesso de criação. Crie um projeto Outro → Somente JSON. Abra o snapshot, desative Autônomo para o piloto, escolha a instalação, Artefato autorizado em Nenhum e REST integral. Selecione a opção com visão para analisar setas em imagens. A leitura com visão depende de modelo visual disponível.
3. No editor do Figma copie o link da página ou use Copy link to selection no frame. Para todo o arquivo remova a consulta após ? da URL de design. Verifique o escopo e a autorização para ler todas as páginas. Use um arquivo por missão.
4. Substitua a URL fictícia no pedido e envie.

~~~text
@blip-architect
Crie o fluxo de homologação do zero para o design
https://www.figma.com/design/Abc123456/Atendimento
Use todas as partes autorizadas. Execute figma.generate em plan e em build com include_catalog e include_memory. Confira cada direção, condição, texto e vínculo. Use notas e fragmentos por parte para decisões confirmadas. Pare e informe IDs se faltarem regras. Não invente entradas, URLs, filas ou credenciais.
Valide os bots e simule caminhos principais, inválidos e exceções com resultados esperados. Para integrações use mocks explícitos. Substitua data.json pela saída principal e grave os demais bots em arquivos JSON separados. Confira os hashes com work2 verify-outputs. Apresente o mapa, a cobertura textual e as pendências do Beholder. Não publique no Builder nem execute operações de produção.
~~~

### Como preparar o desenho

Prefira um frame por estado. Identifique Início, Menu e Fim nos nomes. Use textos editáveis, conectores com direção e rótulos de decisão claros. O plugin percorre a hierarquia, tenta agrupar falas nos estados e reconhece variáveis entre chaves duplas. Um ícone não equivale a uma mensagem. Se o layout misturar notas e mensagens use text_node_ids para escolher somente as falas. Grupos rotulados bot:principal, subbot:vendas, router:entrada, human:humano e exception:erro identificam contextos. Soluções multibot requerem roteador, exceção, atendimento humano e rota do roteador. O pacote gera um documento por bot e a topologia para configuração manual no tenant.

O conector separa evidências explícitas de inferências geométricas e visuais. Uma imagem sem textos estruturados não garante geração. Use a interpretação visual para conferir o sentido de setas e identificar lacunas. Quando a fonte for insuficiente, complemente o design ou esclareça o pedido.

### Contrato da operação

Use o ID do artefato de origem e input.args com pipeline igual a plan. Adicione include_catalog e include_memory com valor true. A leitura cobre a árvore inteira e o índice e as pendências retornam em páginas de 30 por offset. Relacione part com source.read. Use source.note com part, note e fragment para persistir decisões por parte. O fragmento admite overrides, edges, links, roles e ignore. Para corrigir um fragmento grave novamente a parte. Conflitos entre partes bloqueiam a consolidação. O plano é cálculo puro. Para gerar repita a configuração com pipeline igual a build.

Exemplo de argumentos para um desenho com dois estados. Substitua os IDs e regras pelos observados no arquivo.

~~~json
{
  "pipeline":"build",
  "include_memory":true,
  "include_catalog":true,
  "overrides":{
    "10:1":{"id":"menu","start":true,"text_node_ids":["10:2"]},
    "10:3":{"id":"sales","terminal":true}
  },
  "edges":{"10:4":{"value":"1"}},
  "journeys":[{"inputs":["1"],"expected_path":["menu","sales"]}]
}
~~~

- Para uma conexão ambígua indique source e target reais em edges pelo ID do conector e a regra confirmada. value produz igualdade. Para outras condições use conditions do compilador. fallback indica saída padrão e automatic indica uma passagem sem aguardar entrada. Em links, use um ID de evidência do desenho para ligações confirmadas que não estejam no grafo. Exclusões em ignore exigem motivo.
- Em overrides, variables gera SetVariable. scripts recebe objetos com recipe, input e output. As receitas disponíveis são digits, trim, lower e parseJson. O plugin gera JavaScript e verifica a sintaxe. Não executa código fornecido pelo desenho. Scripts personalizados e requisitos adicionais exigem manutenção específica e testes.
- Uma anotação como GET /clientes busca método e rota. Para vincular um contrato use apis com objetos como {"id":"get_client","resource":"clientEndpoint"}. O vínculo deve ser único e ter destino. GET e HEAD geram ProcessHttp com referência a recurso HTTPS que o administrador precisa configurar. Escritas, inclusive POST de consulta, exigem tratamento de contrato aprovado. Nunca reproduza segredos, corpos ou scripts de uma coleção. Se for apenas uma mensagem, use message_only com fundamento.
- desk recebe o nome confirmado da fila para MergeContact com Team e ForwardToAgent. A configuração real do Desk, filas, endereços e horários precisa ser conferida no cliente. Para simular, use desk com queue, address e horários no formato do simulador. ProcessHttp e scripts exigem mocks por estado:fase:índice.
- Sem journeys explícitas o plugin gera casos simples de igualdade e fallback até terminais alcançáveis. Não abrange todas as combinações nem executa integrações reais. Forneça trajetórias esperadas para ações, erros e exceções. Até 100 casos por build. Falha de jornada impede a entrega de documentos. Ausência de casos resulta em simulation_pending. Execute novamente build com jornadas para obter um comprovante integral verificável.

### Caso de aceite e rastreabilidade

Crie três frames com os nomes Início, Fim Comercial e Fim Inválido. Insira uma fala por frame. Ligue o primeiro ao comercial com o rótulo 1 e ao inválido com fallback. Para o piloto, use IDs de estado menu, sales e invalid em overrides. Simule entrada 1 com caminho menu → sales e 9 com menu → invalid. Espere três estados compilados, duas transições internas, duas jornadas aprovadas e zero ambiguidades. Inverta uma seta ou remova seu destino e confirme que a próxima geração solicita esclarecimento.

Em Beholder → Plugins e MCP, confira plugin.source, plugin.mapping e os recibos de figma.generate. Compare nós, textos, transições, hashes e IDs de saída. A cobertura estrutural compara estados compilados com estados mapeados. A cobertura textual compara textos usados com textos visíveis, inclusive anotações. As transições validadas indicam vínculos internos aceitos pelo compilador. Nada disso comprova sozinho fidelidade ao atendimento real. Verifique itens excluídos, falhas visuais e roteamento entre bots.

Exporte o NDJSON completo de uma missão concluída e rode `python auditar_work2.py missao.ndjson`. O verificador compara origem, release, mapa, recibos, saídas e jornadas. Exige pelo menos uma jornada no build e um snapshot verificado. Uma alteração isolada no mapa invalida a conferência. O arquivo contém dados privados e não é uma assinatura digital. Antes de publicar importe em homologação, configure os recursos e valide jornadas no canal real.


## Atualização de 2.2.0 para 2.2.1
Atualize o Van Gogh antes de importar e publicar esta versão. Selecione a instalação no Studio e use o link do Figma em modo profundo com @blip-architect em projeto somente JSON. Confira no Beholder a fonte, a chamada inicial de planejamento, o build e os recibos. O build exige cobertura completa e ao menos uma jornada aprovada, sem falhas, para liberar a entrega. Revise a fidelidade ao design e homologue no ambiente de teste antes da publicação.
