# Relatório de Análise Exploratória de Dados (AED)

**Projeto:** Previsão da Bandeira Tarifária (CK0444 — Engenharia de Sistemas Inteligentes)  
**Script da análise:** [`analise_exploratoria.py`](../analise_exploratoria.py)

---

## 1. Visão Geral das Bases e Estrutura Temporal

O script [`baixar_dados.py`](../baixar_dados.py) consolida dados públicos da **ANEEL** (bandeiras acionadas), **ONS** (EAR, ENA e Carga diárias) e **CCEE** (PLD mensal e GSF aproximado) em duas tabelas versionadas via DVC:

| Arquivo | Dimensão | Cobertura temporal | Meses rotulados | Observação |
|---|---:|---|---:|---|
| `dataset_modelagem.csv` | 144 × 47 | `2015-01` a `2026-12` | 143 (`2015-01` a `2026-11`) | Base principal (ANEEL + EAR + ENA + Carga + PLD) |
| `dataset_modelagem_gsf.csv` | 36 × 48 | `2024-01` a `2026-12` | 35 (`2024-01` a `2026-11`) | Base secundária incluindo `gsf_aprox_sin_m2` |

**Prevenção contra vazamento de dados (*data leakage*):** cada linha representa o mês-alvo `M`, e todas as features utilizam exclusivamente dados de `M-1` (`*_m1`), exceto `gsf_aprox_sin_m2` (defasada em 2 meses devido ao atraso de contabilização da CCEE) e `mes_do_ano` (variável determinística de calendário).

---

## 2. Auditoria de Qualidade e Racional de Recorte dos Dados

- **Duplicatas:** `0` duplicatas na coluna `mes` em ambos os datasets.
- **Meses parciais:** em `dados/ear_mensal.csv`, `2026-12` possui apenas **5 dias** registrados em todos os subsistemas (`N`, `NE`, `S`, `SE`) e está corretamente marcado com `completo=False`, evitando vazamento de médias parciais para as features.
- **Mapeamento exato de valores ausentes (`dataset_modelagem.csv`):**
  - `2015-01`: 41 features ausentes (apenas `pld_*_m1` de `2014-12` está presente; não há EAR/ENA/Carga de 2014-12 nem `bandeira_m1` anterior ao início do sistema).
  - `2015-02`: 4 features ausentes (`ear_var_mes_*_m1`), pois `diff()` exige o mês `2014-12`.
  - `2026-12`: rótulos `bandeira` e `cobranca` ausentes (mês futuro a prever), com todas as 44 features de `2026-11` completas.
- **Recorte recomendado para modelagem:**
  - Usar **`2015-03` a `2026-11` (`141` meses)** quando incluir `ear_var_mes_*_m1` (100% completo, zero `NaN`), ou **`2015-02` a `2026-11` (`142` meses)** se omitir/imputar `ear_var_mes`.
  - Reservar **`2026-12`** exclusivamente para inferência futura/demonstração.
  - Manter **`dataset_modelagem_gsf.csv`** (35 meses rotulados sem `NaN`) como experimento secundário.

---

## 3. Comportamento da Variável-Alvo (`bandeira` e `cobranca`)

| Bandeira (`bandeira`) | Contagem | Percentual | Alvo binário (`cobranca`) |
|---|---:|---:|---|
| `Verde` | 69 | 48,25% | `0` — 69 meses (48,25%) |
| `Vermelha P1` | 26 | 18,18% | `1` — 74 meses (51,75%) |
| `Amarela` | 25 | 17,48% | — |
| `Vermelha P2` | 15 | 10,49% | — |
| `Escassez Hídrica` | 8 | 5,59% | — |

![Série Temporal das Bandeiras](figuras_aed/01_serie_temporal_bandeiras.png)

### Persistência Temporal e Regimes Históricos
- **Inércia binária elevada:** na transição `cobranca_m1 -> cobranca`, **83,8%** dos meses permanecem no mesmo estado (`0 -> 0`: 57/68 = 83,8%; `1 -> 1`: 62/74 = 83,8%). A correlação de Spearman entre `cobranca_m1` e `cobranca` é **`0,6757`**.
- **Regimes marcantes:**
  - `2015-01` a `2016-01`: 13 meses seguidos em `Vermelha P1`.
  - `2021-09` a `2022-04`: 8 meses em `Escassez Hídrica` (bandeira extraordinária da crise hídrica de 2021, não reativada depois).
  - `2022-05` a `2024-06`: **26 meses consecutivos** em `Verde`.
  - `2024-07` a `2026-11`: retomada de alternância entre `Verde`, `Amarela`, `Vermelha P1` e `Vermelha P2`.

![Distribuição e Matriz de Transição](figuras_aed/02_distribuicao_e_transicao_alvo.png)

---

## 4. Sazonalidade, Tendências Estruturais e Poder Discriminativo

![Sazonalidade Mensal e Composição Anual](figuras_aed/03_sazonalidade_mensal_anual.png)

- **Sazonalidade hidrológica:** nos meses úmidos (`jan–abr`), a taxa histórica de cobrança fica entre **33% e 42%**; nos meses secos (`jul–nov`), sobe para **58% a 67%**.
- **Separação entre `Verde (0)` e `Cobrança (1)` (teste Mann-Whitney U):**
  - `pld_medio_m1`: mediana **R$ 84,71/MWh** (`Verde`) vs **R$ 231,58/MWh** (`Cobrança`), $p < 10^{-5}$.
  - `ear_fim_SE_m1`: mediana **54,93%** (`Verde`) vs **36,06%** (`Cobrança`), $p < 10^{-5}$.
  - `ear_fim_NE_m1`: mediana **62,20%** (`Verde`) vs **40,96%** (`Cobrança`), $p = 0{,}00022$.
  - `ena_bruta_regiao_percentualmlt_NE_m1`: mediana **57,47%** vs **43,03%**, $p = 0{,}00154$.
- **Viés de tendência na Carga (`carga_cargaenergiamwmed_SE_m1`):** a carga cresce fortemente com o tempo ($r = 0{,}754$ entre 2015 e 2026), e a EAR do SE/CO também sobe no período ($r = 0{,}574$). Como 2022–2024 concentrou 26 meses seguidos de bandeira Verde com carga já mais alta, a carga média bruta é maior em `Verde` (40.111 MWmed) do que em `Cobrança` (38.374 MWmed) — um caso claro de **confusão por tendência secular**.

![Boxplots por Bandeira](figuras_aed/04_features_por_bandeira_boxplots.png)

![Tendência Temporal Carga EAR PLD](figuras_aed/07_tendencia_temporal_carga_ear_pld.png)

---

## 5. Correlações e Multicolinearidade

- **Top correlações de Spearman com `cobranca`:** `cobranca_m1` (`0,6757`), `pld_NE_m1` (`0,5507`), `pld_medio_m1` (`0,5456`), `pld_SE_m1` (`0,5130`), `ear_fim_SE_m1` (`-0,4374`), `ear_media_SE_m1` (`-0,4078`), `ear_fim_NE_m1` (`-0,3113`).
- **Redundância severa:** existem **19 pares de features com $|r| \ge 0{,}95$** (ex.: `ear_media_NE_m1` × `ear_min_NE_m1` = `0,9967`; `pld_S_m1` × `pld_SE_m1` = `0,9954`; `ena_bruta_regiao_mwmed_NE_m1` × `ena_armazenavel_regiao_mwmed_NE_m1` = `0,9927`; `ear_var_mes_SE_m1` × `ena_armazenavel_regiao_mwmed_SE_m1` = `0,9595`).

![Correlações e Multicolinearidade](figuras_aed/05_correlacoes_e_multicolinearidade.png)

---

## 6. Análise do Dataset Secundário com GSF (`2024-01` a `2026-11`)

- Na janela de 35 meses rotulados, `gsf_aprox_sin_m2` apresenta média **0,9097** (mediana `0,9033`) em meses `Verde` contra **0,7882** (mediana `0,7597`) em meses com cobrança.
- Sua correlação de Spearman com `cobranca` é **`-0,4924`** (Mann-Whitney $p = 0{,}00430$), superando `pld_medio_m1` (`0,4586`) e `ear_fim_SE_m1` (`-0,0623`) nessa janela recente em que os reservatórios permaneceram em patamar mais confortável.

![Análise do GSF 2024-2026](figuras_aed/06_analise_gsf_2024_2026.png)

---

## 7. Implicações Diretas para as Próximas Etapas

1. **Validação temporal obrigatória:** proibir split aleatório; usar *walk-forward* / *TimeSeriesSplit* para respeitar a inércia de `cobranca_m1` (83,8%) e avaliar capacidade real de detectar transições de bandeira.
2. **Alvo principal binário (`cobranca`):** equilibrado (51,75% vs 48,25%) e robusto à descontinuidade da classe `Escassez Hídrica`; classificação multiclasse deve ser tratada com cautela ou agrupamento dessa classe extraordinária.
3. **Seleção/engenharia de atributos:** eliminar redundâncias entre `ear_fim`/`ear_media`/`ear_min` e `ena_bruta`/`ena_armazenavel`, além de avaliar transformação da carga (ex.: variação percentual ou desvio sazonal) para evitar viés de tendência temporal.
