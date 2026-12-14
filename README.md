# BLIP Architect 2.0.0

Plugin independente para o protocolo portátil v2 do Van Gogh. Inclui 18 operações, das quais 13 são cálculos habilitados no Work 2. A implantação do adaptador é separada da publicação do manifesto. A gravação remota vem desativada.

Consulte [o guia de instalação, uso e homologação](docs/GUIA.md). Os relatórios de versões anteriores são históricos. O guia atual é incorporado ao manifesto com `python sync_guide.py`. A referência para o operador fica em registry.example.json.

Execute em ambiente Python 3.12 isolado

```bash
python -m pip install '.[server,tests]'
python -m pytest -q
python sync_guide.py --check
```

A simulação usa dados fictícios. Nenhum teste automático do pacote envia comandos a um bot real.
