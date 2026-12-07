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

