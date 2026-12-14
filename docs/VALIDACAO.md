# BLIP Architect 2.1.0 • Evidências e limites

O pacote foi testado localmente com o código fornecido do Van Gogh e com o export original e o candidato de 165 blocos. Os arquivos do cliente não acompanham o repositório. O relatório de referência e os testes do kit orientam as regras de domínio implementadas em Python. Não é necessário carregar esses arquivos em tempo de execução.

## Verificações

- 76 testes do plugin, incluindo os 49 testes anteriores. A suíte cobre os scripts sintéticos do menu, reparo de assinaturas, escopo, conflitos, cartões, encaminhamentos, Figma e limites.
- 41 testes nos arquivos test_plugin_managed, test_plugin_portable_v2, test_portable_plugin_contract, test_specialist_github_import e test_specialist_production_security do host.
- Leitura do ZIP por parse_repository_archive, validação por checked_bundle e captura do adapter.json por managed.capture. O teste usa um commit sintético local. O digest da versão publicada deve ser conferido no painel.
- Execução local do gerenciador via POST /run, com worker descartável e dependências compatíveis da base. Saúde, flow.validate e as oito operações specialist foram exercitadas. O teste de plano reproduziu por igualdade estrutural o JSON com filtroData. A simulação percorreu uma falha 503 seguida de 200 até o bloco de entrega.
- O relatório de flow.validate para o candidato de referência contém 82 scripts verificados, zero erros e 169 avisos. Inclui regras herdadas e verificações adicionais. Um aviso pode se repetir em mais de uma análise. Isso não equivale à auditoria menor do kit anterior.

## Limites

As provas usam um executor local, sem GitHub, sessão real de Studio, persistência em produção, credenciais de rede ou bot real. O histórico e as fontes autorizadas são geridos pelo host. A ativação de Work, o acesso às fontes por cliente e os planos precisam ser conferidos no ambiente instalado. O plugin não altera o host nem concede a si mesmo autorização de rede.

O validador encontra padrões conhecidos. JavaScript arbitrário e menus dinâmicos não são executados no adaptador. Teste o payload efetivo e valide os efeitos externos no canal. A geração Figma recebe JSON do arquivo com mapeamento explícito. Outros documentos entram como evidência revisada. O plugin não extrai automaticamente todas as interações de uma captura ou de um PDF. A política de aprendizado exige revisão e inclusão de testes, sem retreinamento autônomo.
