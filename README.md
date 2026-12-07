# **Previsão da Bandeira Tarifária**

Repositório do projeto de Engenharia de Sistemas Inteligentes (CK0444) dedicado à coleta, consolidação e versionamento de dados públicos do setor elétrico brasileiro para previsão mensal do acionamento das bandeiras tarifárias.

# **Estrutura do Repositório**

* `baixar_dados.py`: Script de coleta e processamento das bases da ANEEL, ONS e CCEE.  
* `dados.dvc`, `dataset_modelagem.csv.dvc`, `dataset_modelagem_gsf.csv.dvc`: Ponteiros de versionamento dos datasets gerenciados pelo DVC (hospedados publicamente em [Adomo74/bandeira-tarifaria-dvc](https://huggingface.co/datasets/Adomo74/bandeira-tarifaria-dvc)).  
* `requirements.txt`: Dependências Python do projeto (incluindo `pandas`, `requests` e `dvc`).  
* `TrabalhoFinal.pdf`: Documentação e especificações da tarefa.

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

Isso irá restaurar automaticamente na raiz do projeto:

* `./dataset_modelagem.csv` (tabela principal de modelagem, 2015 em diante: ANEEL \+ EAR \+ ENA \+ Carga \+ PLD)  
* `./dataset_modelagem_gsf.csv` (tabela secundária incluindo o GSF calculado)  
* `./dados/` (dados brutos em `raw/` e séries mensais intermediárias)

## **3\. Alternativa: Gerar os datasets do zero via script**

Caso queira atualizar os dados diretamente das fontes oficiais (ANEEL, ONS e CCEE):

```
python baixar_dados.py                  # baixa tudo e monta as tabelas
python baixar_dados.py --sem-extras     # apenas ANEEL + EAR (versão mínima)
python baixar_dados.py --sem-gsf        # tudo, exceto GSF
python baixar_dados.py --gsf-lag 3      # altera a defasagem do GSF em meses (padrão: 2)
python baixar_dados.py --pular-download # remonta as tabelas a partir de dados/raw/
```

Nota sobre bloqueios da CCEE: Caso o portal da CCEE limite requisições automáticas (HTTP 403), o script exibirá os links diretos no terminal para download manual em `dados/raw/pld/` ou dados/raw/gsf/, bastando rodar python baixar\_dados.py \--pular-download em seguida.

# **Fontes de Dados e Licenças**

* **ANEEL Dados Abertos** — Acionamento das bandeiras tarifárias (Licença ODbL)  
* **ONS Dados Abertos** — Energia Armazenada (EAR), Energia Natural Afluente (ENA) e Carga de Energia diárias por subsistema (CC-BY 4.0)  
* **CCEE Dados Abertos** — Preço de Liquidação das Diferenças (PLD médio mensal) e geração horária por submercado para cálculo aproximado do GSF (CC-BY 4.0)
---

# **Dicionário do projeto**

## **1. Visão geral**

O projeto prevê a **bandeira tarifária do mês M** a partir de dados do **mês M-1**. O alvo é a coluna `bandeira`, com 5 classes. Os dados vêm de três fontes abertas:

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

## **3. Planilhas intermediárias**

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
| `ena_bruta_regiao_mwmed_*` | ENA bruta (MWmed) |
| `ena_bruta_regiao_percentualmlt_*` | ENA bruta (% da MLT) |
| `ena_armazenavel_regiao_mwmed_*` | ENA armazenável (MWmed) |
| `ena_armazenavel_regiao_percentualmlt_*` | ENA armazenável (% da MLT) |
| `carga_cargaenergiamwmed_*` | Carga de energia (MWmed) |
| `pld_N`, `pld_NE`, `pld_S`, `pld_SE` | PLD médio mensal por submercado (R$/MWh) |
| `pld_medio` | Média simples dos quatro PLDs |

ENA e carga só existem a partir de 2015; antes disso as colunas ficam vazias.

### **3.4 `gsf_mensal.csv` (36 linhas, 2023-11 em diante)**

| Coluna | Descrição |
|---|---|
| `mes` | Mês (AAAA-MM) |
| `gsf_aprox_sin` | GSF aproximado do SIN = soma(`GERACAO_MRE`) / soma(`GARANTIA_FISICA_SAZONALIZADA_MRE`) |

A CCEE não publica o GSF pronto, por isso ele é calculado e é uma aproximação.

## **4. Datasets de modelagem**

Cada linha é um **mês-alvo M**. As features vêm do mês M-1, para não haver vazamento de dados.

### **4.1 `dataset_modelagem.csv` (144 linhas x 47 colunas, 2015-01 a 2026-12)**

| Coluna | Tipo | Descrição |
|---|---|---|
| `mes` | texto | Mês-alvo (AAAA-MM) |
| `bandeira` | alvo | Classe a prever |
| `cobranca` | numérico | Cobrança adicional no mês-alvo |
| `ear_fim_*_m1`, `ear_media_*_m1`, `ear_min_*_m1`, `ear_var_mes_*_m1` | feature | EAR do mês anterior, por subsistema (16 colunas) |
| `ena_*_m1` | feature | ENA bruta e armazenável do mês anterior, em MWmed e % MLT, por subsistema (16 colunas) |
| `carga_cargaenergiamwmed_*_m1` | feature | Carga do mês anterior por subsistema (4 colunas) |
| `pld_N_m1`, `pld_NE_m1`, `pld_S_m1`, `pld_SE_m1`, `pld_medio_m1` | feature | PLD do mês anterior |
| `bandeira_m1` | feature | Bandeira do mês anterior |
| `cobranca_m1` | feature | Cobrança do mês anterior |
| `mes_do_ano` | feature | Mês do ano, de 1 a 12 (captura sazonalidade) |

Observações:

* A última linha (2026-12) não tem `bandeira`: é o mês a prever.
* A primeira linha (2015-01) não tem features de EAR, ENA e carga, nem `bandeira_m1`.
* Classes: Verde 69, Vermelha P1 26, Amarela 25, Vermelha P2 15, Escassez Hídrica 8.

### **4.2 `dataset_modelagem_gsf.csv` (36 linhas x 48 colunas, 2024-01 a 2026-12)**

Mesma estrutura da tabela principal, mais a coluna `gsf_aprox_sin_m2`, que é o GSF **defasado em 2 meses** (a CCEE contabiliza com atraso). Tem 4 classes, porque a Escassez Hídrica não aparece no período.

## **5. Pendências**

Checklist de acordo com as etapas da especificação do trabalho (`TrabalhoFinal.pdf`).

### **Módulo 1: Pipeline de Dados**

- [x] Extração dos dados (ANEEL, ONS e CCEE) com `baixar_dados.py`
- [x] Limpeza e tratamento (agregação mensal, descarte de meses incompletos)
- [x] Carga: `dataset_modelagem.csv` e `dataset_modelagem_gsf.csv`
- [x] Versionamento dos dados com DVC
- [x] Dicionário de dados
- [ ] Documentar o racional do recorte dos dados (por que 2015 em diante, GSF em tabela separada, defasagem de 1 e 2 meses), para a arguição
- [ ] Decidir o tratamento da classe Escassez Hídrica (manter ou juntar com a Vermelha P2)

### **Módulo 2: Pipeline de Modelos**

- [ ] Definir a métrica de avaliação e a divisão treino/teste (temporal)
- [ ] Criar o baseline (repetir a bandeira do mês anterior)
- [ ] Experimentar modelos candidatos
- [ ] Escolher o modelo campeão
- [ ] Treinar o modelo campeão
- [ ] Gerar o binário do modelo
- [ ] Atualizar o dicionário com o alvo, a métrica e o modelo escolhido

### **Módulo 3: Serviço**

- [ ] Criar a API que encapsula o binário do modelo
- [ ] Definir e documentar os endpoints (entrada e saída)
- [ ] Preparar a demonstração do serviço funcionando (por exemplo, prevendo 2026-12)

### **Entregas**

- [ ] Atualizar o `requirements.txt` com as dependências de modelagem e da API
- [ ] Atualizar este README com como rodar os módulos 2 e 3
- [ ] Enviar o código-fonte pelo SIGAA (líder do grupo) até **08/12/2026**
- [ ] Apresentação e demonstração com arguição oral até **10/12/2026**
