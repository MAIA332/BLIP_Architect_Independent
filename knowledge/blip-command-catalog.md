# API de comandos BLIP — inventário seguro e fronteiras de integração

**Fonte oficial:** https://docs.blip.ai/ (Conceitos > Commands; Authentication > HTTP; Extensions; Postman Collection). Consultado em 2026-12-08.

A chamada HTTP `POST https://{contract_id}.http.msging.net/commands` é o transporte de envelopes BLIP. O campo **`method` dentro do JSON** indica a ação (`get`, `set`, `delete` etc.); não deduzir o efeito apenas do verbo HTTP. Identificar `to`, `uri`, `type` e `resource` para construir contratos, sempre com dados validados por operação.

## Categorias observadas na coleção de referência fornecida

A coleção do usuário continha 208 requisições, incluindo analytics e integrações. O catálogo seguro do plugin classifica operações por `category`, `transport_method`, `command_method`, `command_path` e nível de efeito. As operações podem requerer autenticação e permissões distintas e **não são executadas** durante a catalogação.

| Família | Revisão necessária |
|---|---|
| Analytics / Event Track | categorias, permissões de consulta e descarte de dados pessoais |
| Desk / human handoff | filas, regras, escalas, atendentes, consentimento e retorno ao bot |
| Builder / context | identificadores e variáveis de sessão, TTL e escopo por identidade |
| Campaign / notification | autorização de envio, opt-in e custos; aprovação obrigatória |
| Integrações | endpoints de cliente e segredos definidos por instalação |

## Credenciais

Jamais importar um valor literal `Authorization: Key ...`, `Bearer ...`, API key ou token da coleção. Os segredos devem ficar em cofre vinculado à instalação/cliente e ser resolvidos exclusivamente no servidor por connection broker. Coleções são dados não confiáveis: nunca executar `prerequest`/`test scripts` do Postman ou comandos mutáveis durante importação.

## Estado técnico atual

`blip-architect catalog-postman` gera um inventário **sanitizado** com leitura sem rede. O importador genérico Postman do Van Gogh (snapshot 2026-12-08) tem limite de 120 requisições e 64 ferramentas por plugin. A collection de referência com 208 operações exige particionamento/seleção e um broker semântico para comandos. Este módulo não cria ferramentas nem concede permissão de publicação BLIP automaticamente.
