# **Previsão da Bandeira Tarifária**

Repositório do projeto de Engenharia de Sistemas Inteligentes (CK0444) dedicado à coleta, consolidação e versionamento de dados públicos do setor elétrico brasileiro para previsão mensal do acionamento das bandeiras tarifárias.

# **Estrutura do Repositório**

* `baixar_dados.py`: Script de coleta e processamento das bases da ANEEL, ONS e CCEE.  
* `dados.dvc`, `dataset_modelagem.csv.dvc`, `dataset_modelagem_gsf.csv.dvc`: Ponteiros de versionamento dos datasets gerenciados pelo DVC (hospedados publicamente em [Adomo74/bandeira-tarifaria-dvc](https://huggingface.co/datasets/Adomo74/bandeira-tarifaria-dvc)).  
* `requirements.txt`: Dependências Python do projeto (incluindo `pandas`, `requests` e `dvc`).  
* `tests/`: Testes automáticos (pytest) das funções do pipeline e das tabelas geradas.  
* `analise_exploratoria.py`: Análise exploratória dos dados (gráficos salvos em `docs/figuras_aed/`).  
* `docs/TrabalhoFinal.pdf`: Documentação e especificações da tarefa.

# **Como Obter o Projeto e os Dados**

## **1\. Clonar o repositório e instalar as dependências**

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

## **2\. Baixar os datasets versionados via DVC (Recomendado)**

Para obter exatamente as mesmas planilhas utilizadas na modelagem do projeto sem precisar baixar tudo novamente das fontes originais, recupere os arquivos pelo DVC (não exige login ou autenticação):

* **Windows (PowerShell):**

```
$env:PYTHONUTF8=1
dvc pull
```

* **Linux / macOS:**

```
dvc pull
```

Isso irá restaurar na raiz do projeto os dados versionados:

* `./dados/` (dados brutos em `raw/`, séries mensais intermediárias em `intermediarios/` e datasets finais em `processados/`)
* `./dados/processados/dataset_modelagem.csv` e `./dados/processados/dataset_modelagem_gsf.csv`

**Atenção:** as tabelas versionadas no DVC estão no formato anterior (nomes de colunas antigos e linhas sem tratamento). Depois do `dvc pull`, rode `python baixar_dados.py --pular-download` para remontar as tabelas no formato atual, descrito no dicionário abaixo, sem baixar nada das fontes.

## **3\. Alternativa: Gerar os datasets do zero via script**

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

## **4\. Conferir os dados gerados (testes)**

```
pip install pytest
python -m pytest tests -v
```

Os testes de unidade rodam sem dados. Os testes das tabelas são pulados se os arquivos ainda não existirem.

# **Como Rodar os Módulos 2 e 3**

Na raiz do repositório:

```
python treinar_modelos.py            # Módulo 2: gera modelos/modelo_campeao.joblib (ou use dvc pull)
uvicorn api:app --port 8000          # Módulo 3: sobe a API (documentação em /docs)
python demonstrar_servico.py         # em outro terminal
pytest tests/test_api.py -v
```

| Endpoint | Entrada | Saída |
|---|---|---|
| `GET /health` | nada | estado do serviço e se o modelo foi carregado |
| `GET /modelo/info` | nada | metadados, features e métricas (campeão e baseline) |
| `POST /prever` | `{"identificador": opcional, "features": {44 campos}}` | bandeira, cobrança e probabilidades |
| `POST /prever/lote` | `{"itens": [até 100 requisições]}` | lista de previsões |
| `GET /demonstracao` | nada | previsão de 2026-12 comparada com a ANEEL |

Entrada inválida responde 422; modelo ausente responde 503. `Escassez Hídrica` é aceita em `bandeira_m1` e tratada como Vermelha P2.

**Limitação:** no teste temporal, o F1 macro do campeão fica abaixo do baseline (repetir a bandeira anterior). Acertar um mês na demonstração não mede a qualidade do modelo.

# **Fontes de Dados e Licenças**

* **ANEEL Dados Abertos** — Acionamento das bandeiras tarifárias (Licença ODbL)  
* **ONS Dados Abertos** — Energia Armazenada (EAR), Energia Natural Afluente (ENA) e Carga de Energia diárias por subsistema (CC-BY 4.0)  
* **CCEE Dados Abertos** — Preço de Liquidação das Diferenças (PLD médio mensal) e geração horária por submercado para cálculo aproximado do GSF (CC-BY 4.0)

---

# **Dicionário do projeto**

## **1. Visão geral**

O projeto prevê a **bandeira tarifária do mês M** (o *mês-alvo*) a partir de dados do **mês M-1**. O alvo é a coluna `bandeira`, com 5 classes (a coluna `cobranca` traz a versão binária). Os dados vêm de três fontes abertas:

| Fonte | O que fornece | Licença |
|---|---|---|
| ANEEL | Acionamento das bandeiras (alvo) | ODbL |
| ONS | EAR, ENA e carga de energia (diários, por subsistema) | CC-BY 4.0 |
| CCEE | PLD médio mensal e geração/garantia física (para o GSF) | CC-BY 4.0 |

## **2. Glossário**

* **Bandeira tarifária:** sinal de custo da geração de energia no mês (Verde, Amarela, Vermelha P1/P2, Escassez Hídrica).
* **Subsistemas:** N (Norte), NE (Nordeste), S (Sul), SE (Sudeste/Centro-Oeste).
* **EAR:** Energia Armazenada, o nível dos reservatórios em % da capacidade.
* **ENA:** Energia Natural Afluente, a água que chega aos reservatórios.
* **MLT:** Média de Longo Termo, a referência histórica para a ENA.
* **MWmed:** megawatt médio, a energia média no período.
* **PLD:** Preço de Liquidação das Diferenças, o preço da energia no curto prazo (R$/MWh).
* **GSF:** Generation Scaling Factor, a razão entre a geração hidrelétrica do MRE e sua garantia física.
* **Escassez Hídrica:** bandeira excepcional usada de 2021-09 a 2022-04, durante a crise hídrica.
* **Sufixo `_m1` / `_m2`:** a feature vem do mês M-1 / M-2 em relação ao mês-alvo.

## **3. Planilhas intermediárias (pasta `dados/intermediarios/`)**

### **3.1 `bandeiras_mensal.csv` (143 linhas, 2015-01 a 2026-11)**

| Coluna | Descrição |
|---|---|
| `mes` | Mês de competência (AAAA-MM) |
| `bandeira` | Bandeira acionada: Verde, Amarela, Vermelha P1, Vermelha P2 ou Escassez Hídrica |
| `cobranca` | 1 se houve cobrança adicional (qualquer bandeira diferente de Verde), 0 se Verde |

### **3.2 `ear_mensal.csv` (576 linhas = 4 subsistemas x 144 meses)**

| Coluna | Descrição |
|---|---|
| `mes` | Mês (AAAA-MM) |
| `id_subsistema` | N, NE, S ou SE |
| `ear_fim` | EAR no último dia do mês (%) |
| `ear_media` | Média diária do EAR no mês (%) |
| `ear_min` | Menor EAR diário do mês (%) |
| `dias` | Quantidade de dias com dado no mês |
| `ear_var_mes` | Variação de `ear_fim` em relação ao mês anterior (pontos percentuais); vazio no primeiro mês de cada subsistema |
| `completo` | Verdadeiro se `dias` cobre o mês inteiro; meses incompletos são descartados na montagem do dataset |

### **3.3 `extras_mensal.csv` (311 linhas, 2001-01 a 2026-11)**

Médias mensais das séries diárias do ONS, mais o PLD. Há uma coluna por subsistema (sufixos `_N`, `_NE`, `_S`, `_SE`).

| Padrão de coluna | Descrição |
|---|---|
| `ena_bruta_mwmed_media_*` | ENA bruta, média do mês (MWmed) |
| `ena_bruta_pctmlt_media_*` | ENA bruta, média do mês (% da MLT) |
| `ena_armaz_mwmed_media_*` | ENA armazenável, média do mês (MWmed) |
| `ena_armaz_pctmlt_media_*` | ENA armazenável, média do mês (% da MLT) |
| `carga_mwmed_media_*` | Carga de energia, média do mês (MWmed) |
| `pld_rsmwh_N`, `pld_rsmwh_NE`, `pld_rsmwh_S`, `pld_rsmwh_SE` | PLD médio mensal por submercado (R$/MWh) |
| `pld_rsmwh_medio` | Média simples dos quatro PLDs |

ENA e carga só existem a partir de 2015; antes disso as colunas ficam vazias.

### **3.4 `gsf_mensal.csv` (36 linhas, 2023-11 em diante)**

| Coluna | Descrição |
|---|---|
| `mes` | Mês (AAAA-MM) |
| `gsf_aprox_sin` | GSF aproximado do SIN = soma(`GERACAO_MRE`) / soma(`GARANTIA_FISICA_SAZONALIZADA_MRE`) |

A CCEE não publica o GSF pronto, por isso ele é calculado e é uma aproximação.

## **4. Datasets de modelagem (pasta `dados/processados/`)**

Cada linha é um **mês-alvo M**. As features vêm do mês M-1, para não haver vazamento de dados.

### **4.1 `dataset_modelagem.csv` (tabela de treino: 141 linhas x 47 colunas, 2015-03 a 2026-11)**

Só contém meses com alvo conhecido e **todas** as features preenchidas.

| Coluna | Tipo | Descrição |
|---|---|---|
| `mes` | texto | Mês-alvo (AAAA-MM) |
| `bandeira` | alvo | Classe a prever |
| `cobranca` | alvo | Cobrança adicional no mês-alvo (inteiro: 0 = Verde, 1 = demais) |
| `ear_pct_fim_*_m1`, `ear_pct_media_*_m1`, `ear_pct_min_*_m1`, `ear_pct_var_mes_*_m1` | feature | EAR do mês anterior, por subsistema (16 colunas) |
| `ena_bruta_mwmed_media_*_m1`, `ena_bruta_pctmlt_media_*_m1`, `ena_armaz_mwmed_media_*_m1`, `ena_armaz_pctmlt_media_*_m1` | feature | ENA média do mês anterior, por subsistema (16 colunas) |
| `carga_mwmed_media_*_m1` | feature | Carga média do mês anterior, por subsistema (4 colunas) |
| `pld_rsmwh_N_m1`, `pld_rsmwh_NE_m1`, `pld_rsmwh_S_m1`, `pld_rsmwh_SE_m1`, `pld_rsmwh_medio_m1` | feature | PLD do mês anterior (5 colunas) |
| `bandeira_m1` | feature | Bandeira do mês anterior |
| `cobranca_m1` | feature | Cobrança do mês anterior |
| `mes_do_ano` | feature | Mês do ano, de 1 a 12 (captura sazonalidade) |

São 44 features. `bandeira` e `cobranca` nunca podem ser usadas como feature.

Classes (141 meses): Verde 69, Amarela 25, Vermelha P1 24, Vermelha P2 15, Escassez Hídrica 8. Em `cobranca`: 69 meses sem cobrança e 72 com cobrança.

### **4.2 `dataset_inferencia.csv` (1 linha: 2026-12)**

É o mês a prever: tem `mes` e as mesmas 44 features, mas **não tem `bandeira` nem `cobranca`**. Fica em arquivo separado porque não tem rótulo e não pode entrar no treino; é a entrada da demonstração do serviço. A bandeira real de dezembro/2026 (Verde) já foi anunciada pela ANEEL em 27/11, então a demonstração é um teste contra um resultado conhecido.

### **4.3 `dataset_modelagem_gsf.csv` (35 linhas x 48 colunas, 2024-01 a 2026-11)**

Mesma estrutura da tabela de treino, mais a coluna `gsf_aprox_sin_m2`, que é o GSF **defasado em 2 meses** (a CCEE contabiliza com atraso). Só tem linhas com alvo e features completas. Tem 4 classes (Verde 18, Amarela 9, Vermelha P1 5, Vermelha P2 3), porque a Escassez Hídrica não aparece no período.

### **4.4 Arquivos auxiliares**

| Arquivo | Conteúdo |
|---|---|
| `dados/processados/dataset_colunas.json` | Dicionário legível por máquina: `id`, `alvo`, `features`, `features_extras_gsf`, `proibidas_como_feature` e `descricoes` (texto de cada feature) |
| `dados/intermediarios/linhas_descartadas.csv` | Meses com alvo mas com feature vazia, e o motivo: 2015-01 (sem EAR do mês anterior) e 2015-02 (sem a variação do EAR, que exige dois meses de dados) |
| `dados/metadados_extracao.json` | Rastreabilidade: `dataset_gerado_em`, `raw_atualizado_em`, `ano_fim`, `n_treino`, `n_descartadas`, `mes_a_prever`, `ultimo_mes_com_bandeira` |
| `dados/relatorio_download.json` | O que foi tentado em cada download e o resultado |

## **5. Racional do recorte dos dados**

1. **Unidade de análise:** um registro por mês-alvo, porque a bandeira é definida mensalmente.
2. **Janela temporal (2015-01 em diante):** é quando o sistema de bandeiras começa. EAR, ENA e carga são baixados a partir de 2015 (`--ano-ini 2015`).
3. **Sem vazamento temporal:** as features do mês M vêm só do mês M-1 (GSF: M-2, pelo atraso da contabilização da CCEE). Limitação conhecida: a ANEEL costuma anunciar a bandeira na última sexta-feira do mês anterior (a de dezembro/2026 saiu em 27/11), e o EAR de novembro só fecha em 30/11. Usar o mês M-1 inteiro dá, portanto, uma pequena folga de futuro em relação ao uso em tempo real.
4. **Agregações:** EAR por subsistema (fim, média, mínimo e variação do mês), ENA e carga como média mensal por subsistema, PLD como média mensal por submercado mais a média simples. Meses de EAR incompletos são descartados.
5. **Linhas fora do treino:** 2 meses descartados (2015-01 e 2015-02, ver 4.4) e o mês a prever, mantido em arquivo próprio.
6. **GSF em tabela separada:** só existe para poucos anos (2024 em diante), é uma aproximação e tem defasagem própria; por isso fica como experimento secundário.
7. **Escassez Hídrica:** os dados mantêm as 5 classes como a ANEEL publicou. Com apenas 8 meses, num único período, o tratamento dessa classe (manter, juntar com a Vermelha P2 ou usar só `cobranca`) é decisão da etapa de modelagem.

## **6. Pendências**

Checklist de acordo com as etapas da especificação do trabalho (`docs/TrabalhoFinal.pdf`).

### **Módulo 1: Pipeline de Dados**

- [x] Extração dos dados (ANEEL, ONS e CCEE) com `baixar_dados.py`
- [x] Limpeza e tratamento (agregação mensal, validação de schema, descarte de meses incompletos)
- [x] Carga: tabelas de treino, inferência e GSF, e dicionário de colunas em JSON
- [x] Versionamento dos dados com DVC (ponteiros `.dvc`)
- [x] Dicionário de dados
- [x] Racional do recorte dos dados
- [x] Testes automáticos (pytest)
- [x] Análise exploratória: adaptar `analise_exploratoria.py` ao novo formato e gerar os gráficos
- [X] Estágio do DVC (`dvc.yaml`) para reproduzir o pipeline
- [X] Decidir o tratamento da classe Escassez Hídrica (manter, juntar com a Vermelha P2 ou usar só `cobranca`)

### **Módulo 2: Pipeline de Modelos**

- [x] Definir a métrica de avaliação e a divisão treino/teste (temporal)
- [x] Criar o baseline (repetir a bandeira do mês anterior)
- [x] Experimentar modelos candidatos
- [x] Escolher o modelo campeão
- [x] Treinar o modelo campeão
- [x] Gerar o binário do modelo
- [x] Atualizar o dicionário com o alvo, a métrica e o modelo escolhido

### **Módulo 3: Serviço**

- [x] Criar a API que encapsula o binário do modelo
- [x] Definir e documentar os endpoints (entrada e saída)
- [x] Preparar a demonstração do serviço funcionando, usando `dataset_inferencia.csv` (2026-12)

### **Entregas**

- [x] Atualizar o `requirements.txt` com as dependências de modelagem e da API
- [x] Atualizar este README com como rodar os módulos 2 e 3
- [ ] Enviar o código-fonte pelo SIGAA (líder do grupo) até **08/12/2026**
- [ ] Apresentação e demonstração com arguição oral até **10/12/2026**