# **Previsão da Bandeira Tarifária**

Trabalho final da disciplina **Engenharia de Sistemas Inteligentes (CK0444)**, Departamento de Computação da Universidade Federal do Ceará (UFC), semestre 2026.2, Prof. Lincoln S. Rocha.

O projeto prevê o acionamento mensal da bandeira tarifária de energia a partir de dados públicos, em três módulos: pipeline de dados, pipeline de modelos e serviço (API).

## **Equipe**

* João Átila (líder)
* Romulo Emanuel
* Gabriel Garcia
* Gabriel Aquino

# **Arquitetura**

```mermaid
flowchart LR
    F[ANEEL, ONS, CCEE] --> D[baixar_dados.py<br>pipeline_dados]
    D --> T[(dados/processados)]
    T --> A[analise_exploratoria.ipynb]
    T --> M[treinar_modelos.py<br>pipeline_modelos]
    M --> B[(modelo_campeao.joblib)]
    B --> S[api.py<br>servico]
    T -->|dataset_inferencia.csv| S
    S --> C[Cliente<br>demonstrar_servico.py]
```

Os módulos se comunicam por arquivos: o pipeline de dados grava as tabelas, o treino gera o binário e a API apenas o carrega. O preparo das features fica dentro do pipeline salvo no binário, então treino e serviço transformam os dados da mesma forma.

# **Estrutura do Repositório**

```
.
├── api.py                      # Módulo 3: API
├── baixar_dados.py             # Módulo 1: coleta e montagem dos dados
├── treinar_modelos.py          # Módulo 2: experimentos e treino
├── demonstrar_servico.py       # demonstração do serviço
├── analise_exploratoria.ipynb
├── dvc.yaml
├── dvc.lock
├── requirements.txt
├── README.md
├── pipeline_dados/             # funções do Módulo 1
├── pipeline_modelos/
│   ├── __init__.py
│   └── preparo.py              # preparo das features
├── servico/
│   ├── __init__.py
│   ├── modelo.py               # carga do binário e inferência
│   └── schemas.py              # contratos de entrada e saída
├── tests/
│   ├── conftest.py
│   ├── test_api.py
│   ├── test_dataset.py
│   └── test_pipeline.py
├── dados/                      # via DVC
│   ├── raw/
│   ├── intermediarios/
│   └── processados/
├── modelos/                    # via DVC: modelo_campeao.joblib
├── relatorios/modelos/         # métricas e comparação de candidatos
└── docs/
    ├── dicionario.md           # dicionário de dados e racional do recorte
    ├── imagens/                # figuras da análise exploratória
    └── TrabalhoFinal.pdf
```

# **Como Obter o Projeto e os Dados**

## **Clonar o repositório e instalar as dependências**

```
git clone https://github.com/joaoatilamonteiro/trabalho-final-engenharia-sistemas-inteligentes.git
cd trabalho-final-engenharia-sistemas-inteligentes

python -m venv .venv
```

Ative o ambiente virtual e instale os pacotes:

* **Windows (PowerShell):**

```
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

* **Linux / macOS:**

```
source .venv/bin/activate
pip install -r requirements.txt
```

# **Reproduzir o Pipeline com DVC**

## **Baixar os dados e o modelo**

Para obter os dados e artefatos usados no projeto sem baixar tudo das fontes originais (não exige login):

* **Windows (PowerShell):**

```
$env:PYTHONUTF8=1
dvc pull
```

* **Linux / macOS:**

```
dvc pull
```

Isso restaura `dados/` (brutos, intermediários e processados), `modelos/modelo_campeao.joblib` e os relatórios em `relatorios/modelos/`.

Se as tabelas baixadas não baterem com o [dicionário](docs/dicionario.md), rode `python baixar_dados.py --pular-download` para remontá-las.

## **Executar o pipeline**

```
dvc repro
```

Executa os estágios do `dvc.yaml` (`preparar_dados`, `analise_exploratoria` e `treinar_modelos`), rodando só o que mudou. Use `dvc repro -f` para forçar tudo. No Windows, defina antes `$env:PYTHONUTF8=1`. A API não faz parte do pipeline.

# **Alternativa: Reproduzir do Zero**

## **1\. Gerar os datasets**

Caso queira atualizar os dados diretamente das fontes oficiais (ANEEL, ONS e CCEE):

```
python baixar_dados.py                  # baixa tudo e monta as tabelas
python baixar_dados.py --sem-extras     # apenas ANEEL + EAR (versão mínima)
python baixar_dados.py --sem-gsf        # tudo, exceto GSF
python baixar_dados.py --gsf-lag 3      # altera a defasagem do GSF em meses (padrão: 2)
python baixar_dados.py --pular-download # remonta as tabelas a partir de dados/raw/
```

Nota sobre bloqueios da CCEE: caso o portal da CCEE limite requisições automáticas (HTTP 403), o script exibirá os links diretos no terminal para download manual em `dados/raw/pld/` ou `dados/raw/gsf/`, bastando rodar `python baixar_dados.py --pular-download` em seguida.

O script gera em `dados/processados/` `dataset_modelagem.csv` (treino), `dataset_inferencia.csv`, `dataset_modelagem_gsf.csv` e `dataset_colunas.json`; em `dados/intermediarios/` as séries mensais e `linhas_descartadas.csv`; e em `dados/` `metadados_extracao.json` e `relatorio_download.json`.

## **2\. Treinar o modelo (Módulo 2)**

O `dvc pull` já traz o modelo treinado. Para treinar de novo:

```
python treinar_modelos.py
```

A divisão é temporal (teste a partir de 2025-01), a métrica é o F1 macro e o campeão é escolhido só pela validação temporal no treino. A Escassez Hídrica é tratada como Vermelha P2. O campeão é um Extra Trees, retreinado com todos os meses até 2026-11.

| F1 macro no teste | Valor |
|---|---|
| Baseline (repetir a bandeira anterior) | 0,593 |
| Extra Trees (campeão) | 0,305 |

**Limitação:** o campeão não supera o baseline no teste. Acertar um mês na demonstração não mede a qualidade do modelo. Detalhes em `relatorios/modelos/metricas_campeao.json`.

## **3\. Subir o serviço (Módulo 3)**

```
uvicorn api:app --port 8000          # sobe a API (documentação em /docs)
python demonstrar_servico.py         # em outro terminal
```

| Endpoint | Entrada | Saída |
|---|---|---|
| `GET /health` | nada | estado do serviço e se o modelo foi carregado |
| `GET /modelo/info` | nada | metadados, features e métricas (campeão e baseline) |
| `POST /prever` | `{"identificador": opcional, "features": {44 campos}}` | bandeira, cobrança e probabilidades |
| `POST /prever/lote` | `{"itens": [até 100 requisições]}` | lista de previsões |
| `GET /demonstracao` | nada | previsão de 2026-12 comparada com a ANEEL |

## **4\. Rodar os testes**

```
python -m pytest tests -v
```

# **Análise Exploratória**

Gerada por `analise_exploratoria.ipynb`.

## **Série temporal das bandeiras**

![Série temporal das bandeiras](docs/imagens/01_serie_temporal_bandeiras.png)

## **Distribuição e transição do alvo**

![Distribuição e transição do alvo](docs/imagens/02_distribuicao_e_transicao_alvo.png)

## **Sazonalidade mensal e anual**

![Sazonalidade mensal e anual](docs/imagens/03_sazonalidade_mensal_anual.png)

## **Features por bandeira**

![Features por bandeira](docs/imagens/04_features_por_bandeira_boxplots.png)

## **Correlações e multicolinearidade**

![Correlações e multicolinearidade](docs/imagens/05_correlacoes_e_multicolinearidade.png)

## **GSF de 2024 a 2026**

![GSF de 2024 a 2026](docs/imagens/06_analise_gsf_2024_2026.png)

## **Tendência de carga, EAR e PLD**

![Tendência de carga, EAR e PLD](docs/imagens/07_tendencia_temporal_carga_ear_pld.png)

# **Fontes de Dados e Licenças**

* **ANEEL Dados Abertos** — Acionamento das bandeiras tarifárias (Licença ODbL)  
* **ONS Dados Abertos** — Energia Armazenada (EAR), Energia Natural Afluente (ENA) e Carga de Energia diárias por subsistema (CC-BY 4.0)  
* **CCEE Dados Abertos** — Preço de Liquidação das Diferenças (PLD médio mensal) e geração horária por submercado para cálculo aproximado do GSF (CC-BY 4.0)