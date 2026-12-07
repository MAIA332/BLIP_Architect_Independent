# BLIP Architect — repositório de plugin independente

Este repositório foi preparado para ser publicado **separadamente** do Van Gogh.
A plataforma importa apenas `manifest.json`, `prompts/`, `tools/`, `knowledge/`,
`blueprints/`, `workflows/`, `schemas/` e `evaluations/` como **dados versionados**.
Arquivos `.py`, imagens, executáveis e dependências **não são executados pelo Core**
ao sincronizar. O compilador é implantado como um serviço isolado e autenticado.

## Funcionalidade executável

- **Contrato IR tipado:** bots de roteamento, principal, exceções e humano;
  estados, transições, condições, fallback, textos, ações HTTP de entrada/saída.
- **Compilador Builder:** exporta um arquivo JSON por bot e `topology.json`.
- **Validação estática:** identidades, referências, reachability, validação HTTP,
  tipos de ações, raízes, orçamento e hash SHA-256.
- **Simulação determinística:** `equals`, `contains`, `exists`, fallbacks e
  rastreamento de conversa. A simulação nunca executa chamadas HTTP ou scripts.
- **Figma:** análise semântica de frames, componentes, textos e reações usando
  JSON da API REST. Não inventa condições, lógica ou credenciais.
- **Integrações HTTP:** ações `ProcessHttp` tipadas com variáveis de segredo,
  respostas em variáveis e aprovação explícita para mutações; configuração
  concreta de API/segredo é realizada na instalação do cliente.
- **Pacote de implantação:** `builder/*.json`, `topology.json`, `manual_setup.json`,
  `validation.json` e instruções de revisão.

**Limites:** o Builder de cada cliente precisa aceitar o JSON importado antes de
uma declaração de compatibilidade em produção. Rotas entre subbots, chaves de
roteador e filas de atendimento humano exigem configuração na plataforma.
Ações JavaScript arbitrárias não são geradas nem executadas automaticamente.
O serviço não realiza publicação/alteração no tenant BLIP.

## Publicar no GitHub

1. Crie um repositório independente (por exemplo `sua-org/blip-architect`)
   com o conteúdo deste ZIP na **raiz**; defina uma branch explícita (`main` ou
   `release/v1`) e publique.
2. No Van Gogh, crie o plugin com ID `blip-architect` e vincule `owner/repo`
   + `branch` na aba **Specialist Runtime**. Para repo privado, informe a
   conexão GitHub App autorizada e o installation ID.
3. Sincronize o commit; revise o draft; publique/ative release. A atualização
   da branch não modifica automaticamente releases ou missões existentes.
4. Instale o release para cada `client_key` diferente. Importe conhecimento
   do GitHub; revise e aprove cada fonte para que ela entre na recuperação.
5. Implante o compilador como serviço **independente** e aponte o Core para
   ele com `NEVE_BLIP_ADAPTER_URL` e `NEVE_BLIP_ADAPTER_KEY`.
6. Gere e valide, rode simulações, revise APIs e teste a importação Builder
   num tenant BLIP antes de publicar bots em produção.

## Compilador local

```bash
python -m pip install -e '.[server,tests]'
blip-architect compile examples/solution.json --output solution-builder.zip
blip-architect validate path/to/builder-flow.json
blip-architect simulate path/to/builder-flow.json --inputs '["menu","atendente"]'
pytest -q
```

Para deploy isolado em Coolify/Docker, faça build do `Dockerfile`, associe rede
privada e configure `BLIP_ADAPTER_KEY` com no mínimo 32 caracteres aleatórios.
O serviço disponibiliza `GET /health` e rotas autenticadas `POST /v1/compile`,
`/v1/validate`, `/v1/simulate` e `/v1/figma/interpret` (bearer). Não exponha
`8799` publicamente sem autenticação de rede, TLS e rate limit.

## Integração Core

- `POST /api/v1/specialists/installations/{id}/adapters/blip/compile`
- `POST /api/v1/specialists/installations/{id}/adapters/blip/validate`
- `POST /api/v1/specialists/installations/{id}/adapters/blip/simulate`
- `POST /api/v1/specialists/installations/{id}/adapters/blip/figma/interpret`

A instalação e o plugin são conferidos no Core antes da chamada; chaves do
compilador permanecem somente no servidor. `Figma REST OAuth` é uma conexão
separada de `Figma MCP` e depende de credenciais oficiais registradas.

## Testes e critérios de aceitação

CI: `.github/workflows/ci.yml`. `evaluations/golden-cases.json` contém
jornadas de referência; os testes precisam ser ampliados com exports reais
anonimizados de cada tenant e versão-alvo do Builder. Antes da entrega:

- Obter aprovação explícita do cliente para dados e operações mutáveis.
- Verificar isolamento owner/installation/release e a integridade SHA-256.
- Importar JSON em ambiente autorizado do BLIP; publicar e simular jornadas.
- Conferir topologia multi-bot, tempos de resposta, filas e fallbacks.
- Testar integração API real usando credenciais gerenciadas fora do JSON.

## Referências

- https://help.blip.ai/hc/pt-br/articles/4474433224087-Como-importar-o-fluxo-de-um-bot-no-Builder
- https://help.blip.ai/hc/pt-br/articles/4474414931095-Como-definir-a%C3%A7%C3%B5es-globais-no-Builder
- https://hmg-help.blip.ai/docs/en/builder/acao-requisicao-http/
