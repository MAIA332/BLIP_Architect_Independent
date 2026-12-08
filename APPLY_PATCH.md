# Aplicacao do patch BLIP Architect 1.1.0

Aplique o conteudo deste ZIP na raiz de `MAIA332/BLIP_Architect_Independent` (sobrescrever os caminhos existentes), revise `git diff` e execute `python -m pip install -e ".[server,tests]" && pytest -q`.

A mudanca nao deve ser aplicada ao repo Van Gogh. O adaptador Python e um servico independente; sincronizar o plugin apenas importa manifest/prompts/assets versionados.

Para integra-lo ao Van Gogh, veja `docs/VAN_GOGH_COMPATIBILITY_20261208.md`. **Nao** envie arquivos JSON originais, credenciais nem dumps de clientes a este repositorio publico.

Codigo versionado para revisao, sem publicacao/execucao real em BLIP.
