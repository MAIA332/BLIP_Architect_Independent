[Guia de validação 4.0 e limites](docs/QUALIDADE-4.md)

# BLIP Architect 4.0.0

Especialista independente do Van Gogh para Builder, WhatsApp, APIs e Desk. Compatível com o protocolo portátil v2, manifesto 1.0 e API mínima 1.1. São 26 capacidades, das quais 21 de cálculo no Work 2.

## Atualização

Aplique o diferencial sobre 3.3.0 na raiz do repositório independente, ao lado de manifest.json. Consulte [a leitura integral e a auditoria](docs/FIGMA-INTEGRAL.md). Para uma única seleção pequena veja [o roteiro REST](docs/CASO-FIGMA-REST.md). Preserve a pasta .git do seu repositório. Envie à main e sincronize a origem em Plugins. O Van Gogh com adapter-manager instala o adaptador automaticamente. Nenhum serviço adicional no Coolify é necessário.

Publique a release, atualize as ativações e instale a versão no cliente desejado. Verifique a saúde e comece pelos cálculos. O hash da versão nova requer revisão antes de permitir rede e configuração de destinos de escrita. Nunca aprove um hash sem revisar o código. A publicação do fluxo no Builder continua manual.

## Documentação
 
- [Contratos de API e revisão visual](docs/INTEGRACOES-3.md)

- [Guia de instalação e operação](docs/GUIA.md)
- [Contratos e exemplos das novas operações](docs/ESPECIALISTA.md)
- [Verificação local e limites](docs/VALIDACAO.md)
- [Menu sintético](examples/menu.json)

O diretório docs/history e os guias identificados com versões antigas são históricos. Dockerfile, compose.adapter.yml e registry.example.json atendem ao modo externo legado.

Em Python 3.12 com Node.js 20 ou posterior para os testes de texto sintético

```sh
python -m pip install '.[server,tests]'
python -m pytest -q
python sync_guide.py --check
```

O adaptador gerenciado não chama Node.js e não executa JavaScript importado. Os testes Node deste pacote usam modelos sintéticos locais. A ferramenta homologar.py pode gravar no rascunho de um bot de teste com aprovação. Leia o guia antes de usá-la.
