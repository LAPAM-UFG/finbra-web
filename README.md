# FINBRA-web · Finanças municipais (LAPAM)

Site com receitas, despesas e demonstrativos contábeis de municípios, estados e DF, a partir da
**Declaração de Contas Anuais (DCA)** que os entes enviam ao Tesouro Nacional (SICONFI).
Cobre os 7 anexos da DCA de 2013 em diante, mais PIB municipal (IBGE) e IPCA (Banco Central).

**Site:** https://finbra-web.luanviniciusbernardelli.workers.dev

**[Catálogo de dados municipais](https://finbra-web.luanviniciusbernardelli.workers.dev/downloads)** reúne a base integrada de indicadores municipais desde 2013, conjuntos temáticos, dicionários de dados e arquivos detalhados da MUNIC e da DCA. Os formatos de distribuição incluem CSV, Parquet, R e Stata, com recortes por unidade da Federação e por tema. O [guia de preparação](pipeline/DOWNLOADS_ENXUTO.md) descreve a geração dos arquivos.

**[Educação](https://finbra-web.luanviniciusbernardelli.workers.dev/educacao)** apresenta 77 indicadores desde 2013, incluindo matrículas e percentuais por sexo/cor/raça, inclusão, docentes por escola, turmas, infraestrutura, ensino integral, trajetória e Ideb. A busca municipal aceita nome ou código IBGE, com estado opcional. O [conjunto temático](https://finbra-web.luanviniciusbernardelli.workers.dev/downloads?area=educacao) inclui indicadores adicionais à base integrada e está disponível pela [API de dados](worker/API_DADOS.md). Fontes, preparação e agregação em [pipeline/EDUCACAO.md](pipeline/EDUCACAO.md).

## Como funciona

```
                 todo dia 5 (GitHub Actions)
API do Tesouro ──► pipeline Python ──► Cloudflare R2 (bucket privado, Parquet)
                                              │
                    a cada push (GitHub Actions)│ leitura por Range
web/ (React) ──► build ──► Cloudflare Worker ◄─┘
                                │  site + /dados/*
                                ▼
                    navegador: DuckDB-WASM consulta os Parquet
```

- **Não há servidor de banco de dados.** O site roda o DuckDB dentro do navegador (WebAssembly).
  Na primeira visita, baixa de uma vez as tabelas pequenas (entes, indicadores, IPCA…, ~12 MB, que
  ficam em cache por 1 dia). As tabelas grandes são lidas por requisições HTTP com *Range*: ao abrir
  um município, só o trecho do arquivo onde ele está.
- **O R2 continua privado.** Quem entrega os arquivos é o Worker, que tem uma ligação interna com o
  bucket e só expõe as camadas `silver/` e `gold/` em `/dados/`.
- **Duas automações no GitHub:** uma atualiza os dados todo mês; a outra publica o site quando o
  código muda.

| Pasta | O que tem |
|---|---|
| `pipeline/` | extração da API, tratamento em camadas e sincronização com o R2 (Python) |
| `web/` | site em React + Vite + ECharts, com a camada de consultas em `src/dados.ts` |
| `worker/` | Worker da Cloudflare: entrega o site e serve `/dados/*` a partir do R2 |
| `.github/workflows/` | as duas automações |
| `data/` | arquivos de dados locais (fora do git) |

**Onde ficam os dados no computador do laboratório.** Tudo fica no HD externo, em `E:\finbra`, fora do
Dropbox: `data` (as camadas landing, bronze, silver e gold), `micro` (microdados da RAIS e do CAGED) e
`brutos` (os .7z do PDET). O pipeline, o Vite e os testes acham as pastas pelas variáveis de ambiente
do usuário `DATA_DIR=E:\finbra\data`, `TRABALHO_MICRO=E:\finbra\micro` e `TRABALHO_BRUTOS=E:\finbra\brutos`
(sem `DATA_DIR`, vale a pasta `data/` do projeto, como no GitHub). Com o HD desconectado, o pipeline e o
site local não acham os dados; o site publicado não muda, porque lê do R2. O HD é exFAT, sem diário:
use "Ejetar" antes de desconectar.

---

## Montar o ambiente local

### 1. Pré-requisitos

| Programa | Versão | Para quê |
|---|---|---|
| [Git](https://git-scm.com/downloads) | recente | clonar o repositório |
| [Python](https://www.python.org/downloads/) | 3.12 ou mais novo | pipeline de dados |
| [Node.js](https://nodejs.org/) | 22 LTS | site (o `wrangler`, da publicação, exige 22) |

> **Windows:** os comandos usam `py` (o lançador do Python no Windows). No Linux e no macOS, troque
> por `python3`.

### 2. Clonar e instalar

```bash
git clone https://github.com/LAPAM-UFG/finbra-web.git
cd finbra-web

py -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r pipeline/requirements.txt

cd web && npm install && cd ..
```

### 3. Trazer os dados

**Caminho rápido (membros do laboratório):** os dados processados ficam no bucket `lapam-finbra`.
Peça a um administrador uma chave do R2, copie `.env.example` para `.env`, preencha e rode:

```bash
py pipeline/r2.py baixar --camadas silver gold     # ~280 MB, menos de 1 minuto
```

O `.env` fica fora do git; **nunca faça commit dele**.

**Sem acesso ao R2:** gere os dados a partir da API do Tesouro. Ela aceita 1 requisição por segundo,
e a extração é **retomável** (se parar, rode o mesmo comando de novo).

```bash
py pipeline/extract.py --anos 2024 2025 --uf PR    # amostra: Paraná, 2 anos (~15 min)
py pipeline/extract.py --anos 2025                 # um ano do Brasil (~1h50)
py pipeline/extract.py --anos 2013-2025            # carga completa (~23 h)

py pipeline/processar.py                           # camadas, PIB, IPCA, Bolsa Família, INSS e validação
```

> Na primeira vez, o Bolsa Família baixa os pagamentos de todos os meses desde 2013 (~300 MB por mês,
> ~4 h no total); depois, só os meses novos. Para acompanhar à parte: `py pipeline/familias.py --atualizar`.

### 4. Abrir o site

```bash
cd web
npm run dev                     # http://localhost:5180
```

O Vite serve a pasta de dados (`DATA_DIR`, ou `data/`) em `/dados/`, do mesmo jeito que o Worker faz em produção. Para testar a
versão compilada: `npm run build && npm run preview`.

Na primeira visita, o navegador baixa o motor do DuckDB (alguns MB, da CDN jsDelivr); depois
ele fica em cache.

---

## Atualização automática dos dados

Workflow **Atualizar dados** (`.github/workflows/atualizar-dados.yml`):

| | |
|---|---|
| Quando | todo dia 5, às 03h de Brasília; ou manualmente |
| O que faz | baixa silver e gold do R2 → rebaixa da API os **dois últimos exercícios fechados** (os entes retificam declarações) → processa e valida → envia ao R2 só os arquivos que mudaram |
| Duração | ~4 h (a API aceita 1 requisição por segundo; ~5.600 entes por ano) |
| Resultado | o site mostra os dados novos sozinho, sem republicar |

**Rodar manualmente** (por exemplo, para incluir um exercício recém-entregue):
GitHub → aba **Actions** → **Atualizar dados** → **Run workflow** → no campo *Exercícios*, informe
os anos separados por espaço (ex.: `2025 2026`) ou deixe vazio.

Se a validação encontrar um problema estrutural, o workflow para **antes** de enviar ao R2, e o site
continua com os dados anteriores. Logs e tabelas de validação ficam em **Artifacts** na página da
execução, por 90 dias.

Para atualizar à mão, na sua máquina:

```bash
py pipeline/r2.py baixar --camadas silver gold
py pipeline/extract.py --anos 2024 2025 --atualizar
py pipeline/processar.py --anos 2024 2025
py pipeline/r2.py enviar
```

### Vacinação

A partir do dia 16 de cada mês, a tarefa **FINBRA - Captura de vacinacao** consulta o InfoMS no notebook
em que foi configurada. O Agendador verifica a pendência às 06h de Brasília e ao entrar no Windows.
O notebook assina e envia o ZIP com uma chave restrita a essa entrada. O calendário do GitHub às 07h
processa a próxima captura pendente e publica quando ela e os produtos do painel passam na validação.
Se o computador estiver offline, o envio ocorre quando voltar a ficar disponível com a sessão iniciada.
Os registros locais ficam em `%LOCALAPPDATA%\FINBRA\Vacinacao\coletas`.

A rotina `vacinacao` consulta o InfoMS para todos os anos fechados desde 2015. Se o InfoMS estiver indisponível
para o executor, rode `py pipeline/vacinacao_baixar.py --brutos <pasta>/brutos/vacinacao` em uma conexão com
acesso ao painel oficial e use uma pasta nova para a coleta. No ZIP `captura-vacinacao.zip`, inclua as pastas
de cada ano na raiz. Salve o ZIP
em uma branch de coleta deste repositório e informe o SHA do commit no campo **captura_vacinacao** de
**Atualizar demais bases e todos os derivados**, com a rotina `vacinacao` selecionada. A publicação continua
condicionada à validação da captura e dos produtos gerados.

### RREO e RGF (Lei de Responsabilidade Fiscal)

Fonte à parte, com páginas próprias no site (**Responsabilidade fiscal**): o fechamento de cada exercício,
de 2015 em diante (a API não tem esses relatórios antes).

| | |
|---|---|
| Extração | `pipeline/extract_lrf.py`: por ente e exercício, RREO do 6º bimestre e RGF do último período do Executivo, tentando as versões completa e simplificada (municípios pequenos) e o RGF quadrimestral ou semestral |
| Processamento | `pipeline/lrf.py`: `silver/lrf/exercicio=AAAA.parquet` (todas as linhas, na ordem do relatório) e `gold/lrf.parquet` (indicadores por ente e ano: RCL, pessoal ÷ RCL, DCL ÷ RCL, resultado primário e meta, saúde, MDE e FUNDEB) |
| Carga completa | ~46 h na sua máquina (a API só aceita um ente por chamada); retomável: `py pipeline/extract_lrf.py`, depois `py pipeline/lrf.py` |
| Atualização | workflow **Atualizar RREO e RGF** (`atualizar-lrf.yml`), todo dia 15: busca só os entes que ainda não tinham o relatório nos dois últimos exercícios (`--faltantes`) |

Os anexos 8 (educação) e 12 (saúde) do RREO não estão na API; os percentuais de saúde, educação e
FUNDEB vêm do resumo do RREO (anexo 14). Retificações de relatórios já baixados não entram na
atualização mensal; para pegá-las, rode `extract_lrf.py --anos AAAA --atualizar` localmente.

### Educação (SIOPE) e saúde (SIOPS)

Declarações anuais dos entes, com páginas próprias no painel de finanças (**Saúde e educação**) e
tabelas para a IA (`siope_*`, `siops_indicadores`), de 2013 em diante.

| | |
|---|---|
| Educação | `pipeline/siope.py`: API OData do FNDE, uma consulta por tabela, ano e UF (até 2016 o período 1; depois o 6º bimestre). `silver/siope/<tabela>/ano=AAAA/uf=XX.parquet` e `gold/siope/<tabela>.parquet` (indicadores, despesas, receitas, despesas por subfunção, totais e remuneração). Carga completa ~4 h; retomável |
| Remuneração | a fonte traz cada profissional por escola, com o nome. O nome só junta as linhas da pessoa em memória e não é gravado: fica só o agregado por ente, categoria e situação (pessoas, vínculos e estatísticas por pessoa, nulas em grupos com menos de 5). Só dezembro, de 2019 em diante (`--meses 1-12` para os demais, ~7 min por mês) |
| Saúde | `pipeline/siops.py`: série histórica de indicadores municipais do TABNET/DATASUS, uma consulta por UF e ano. `gold/siops/indicadores.parquet` (formato longo: código, indicador, unidade, valor). Só municípios |
| Resumo das páginas | `pipeline/saude_educacao.py` (chamado no fim dos dois): `gold/saude_educacao.parquet`, uma linha por ente e ano com os indicadores das páginas. Indicadores do SIOPE achados pelo texto (os códigos mudam entre anos); os que a fonte deixou de calcular ficam de fora |

Se o OData do SIOPE estiver indisponível, a automação usa o CSV do
[Relatório Gerencial oficial do FNDE](https://www.fnde.gov.br/siope/relatorio-gerencial/dist/)
por `pipeline/siope_gerencial.py`: apenas indicadores do 6º bimestre, sem média entre entes,
validando município/UF, esfera e definição de cada indicador. IDs estaduais e municipais
não são intercambiáveis. Os demais detalhamentos conservam a edição anterior, identificada
em `fontes.siope.indicadores_atualizados` e `gold/siope/indicadores_fonte.json`.
Valores que o próprio serviço devolve com asteriscos são documentados e preservam a célula
anterior; qualquer outra perda de valor bloqueia a atualização. O resumo, a Educação,
comparações, mapas, Raio X, downloads e API são reconstruídos antes da publicação.

### Mercado de trabalho (RAIS e Novo CAGED)

Microdados do PDET (Ministério do Trabalho), baixados à mão do FTP para a pasta de brutos
(`E:/finbra/brutos`, no HD externo: `rais/AAAA/*.7z` e `caged/AAAAMM/*.7z`; precisa do 7-Zip).

| | |
|---|---|
| Totais do painel | `pipeline/trabalho.py`: `silver/trabalho` (somas por município, divisão CNAE e perfil) e `gold/trabalho` (páginas de mercado de trabalho) |
| Perfis prontos do painel | `pipeline/trabalho_perfis.py`: raça/cor, escolaridade e tipos de vínculo dos ativos em 31/12, por município, UF e Brasil. **Versão 2** (padrão): um Parquet por ano em `gold/trabalho/perfis_v2` (contagens **e remuneração média de dezembro** por categoria), com `indice.json` e manifesto candidato; a **versão 1** (`gold/trabalho/perfis`, só contagens) continua intacta como fallback. Cada município concilia com `gold/trabalho/municipios.parquet` (vínculos, `n_rem_dez` e massa de dezembro); categorias ignoradas e vazias permanecem na contagem. O navegador lê só o ano e o recorte escolhidos, sem abrir microdados |
| Microdados | `pipeline/microdados.py`: uma linha por vínculo da RAIS (ativos ou não em 31/12), por estabelecimento e por movimentação do CAGED, com todas as colunas e nomes padronizados entre os anos. Fica em `E:/finbra/micro/silver/trabalho/micro/` (no HD externo; ~25–30 GB), em arquivos por ano e UF ordenados por município, CNAE e CBO. Sobe para o R2 com `py pipeline/r2.py enviar --raiz E:/finbra/micro --camadas silver` (o `indice.json` vai por último); o `baixar` os pula, a menos que se passe `--com-micro` |
| Tabelas da consulta na web | o mesmo script soma os microdados em `gold/trabalho/cubo_uf/ano=AAAA.parquet` (UF × classe CNAE × CBO × sexo × situação × afastamento) e `gold/trabalho/cubo_mun/ano=AAAA.parquet` (município × divisão CNAE × grande grupo CBO × …), ~90 MB por ano; `py pipeline/microdados.py --so cubos` refaz só elas |
| População | população de referência do IBGE em todos os anos (`silver/ibge_populacao.parquet`, de `externos.py`): a publicação do próprio ano (Censos 2010 e 2022, SIDRA 202 e 4709; estimativas de 1º de julho, SIDRA 6579) ou, no ano sem publicação (2023), a do ano anterior; `populacao_ano` diz qual entrou. A mesma regra de `indicadores.populacao_ibge` |
| CAGED por ocupação | `pipeline/trabalho.py` soma os microdados do CAGED em `gold/trabalho/caged_cbo.parquet` (competência × UF/Brasil × família CBO, série com ajustes, salário de admissão com N e admissões fora da faixa); `py pipeline/trabalho.py --so-caged-cbo` refaz só ela e o dicionário |
| Dicionário | `pipeline/dicionario_trabalho.csv`: CBO em todos os níveis (ocupação dos layouts do PDET; família, subgrupo e subgrupo principal da estrutura oficial da CBO 2002, MTE), CNAE, natureza jurídica (Tabela de Natureza Jurídica 2021, CONCLA/IBGE), afastamento, desligamento, vínculo…; vira `gold/trabalho/dicionario.parquet` no `trabalho.py`. Setor institucional, esfera administrativa e faixas de jornada e de tempo no emprego são derivados no site (`web/src/dados.ts`) |
| Tempo | algumas horas para a RAIS 2010–2025 e o CAGED desde 2020; retomável (pula o que já terminou) |

A página **Consulta personalizada** (`/trabalho/consulta`) escolhe a fonte sozinha: se houver
`silver/trabalho/micro/indice.json` (no R2 ou, no servidor local, na pasta dos microdados), UFs e municípios
vêm dos microdados, com todos os recortes e medianas; o Brasil, e tudo quando não há microdados, vem das
tabelas pré-somadas (médias, sem medianas; municípios só com divisão CNAE e grande grupo CBO).
`VITE_MICRODADOS=0 npm run dev` força as tabelas pré-somadas.

Os arquivos públicos não identificam pessoas nem empresas: a unidade é o vínculo (quem tem dois empregos
aparece duas vezes) e não há como seguir o mesmo trabalhador entre anos.

Para atualizar os perfis depois de atualizar os microdados e os totais da RAIS, rode, por exemplo,
`py pipeline/trabalho_perfis.py --micro E:/finbra/micro --base E:/finbra/data --saida E:/finbra/candidato_remuneracao_rais_20261112 --anos 2010 2011 2012 2013 2014 2015 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025`.
Por padrão gera a **versão 2** em `<saida>/gold/trabalho/perfis_v2/` (`ano=AAAA.parquet` e `indice.json`, `versao` 2);
`--versao 1` regera o formato antigo em `<saida>/gold/trabalho/perfis/`. O destino precisa estar separado das origens
(que são só leitura, assim como os candidatos anteriores). Anos validados podem ser retomados (hash, assinatura da
origem e revalidação); o arquivo do ano só ganha o nome final depois de validado. Confira com `py pipeline/testes_perfis.py`.

Colunas da versão 2, em toda linha (inclusive `total/total`): as da versão 1 (`ano`, `escopo`, `variavel`, `codigo`,
`vinculos`, `total`) mais `massa_dez_centavos` (BIGINT, nulo), `n_rem_dez` (BIGINT) e `remuneracao_media_dez` (DOUBLE, nulo,
em R$). É a remuneração **nominal de dezembro** (`rem_dezembro_nom`, BRL): só valores maiores que zero entram na massa
(somada em centavos inteiros, exata) e em `n_rem_dez`; a média é `massa / 100 / vínculos` com **todos** os vínculos
ativos do grupo no denominador (a regra do painel em `trabalho.py`). Sem nenhum valor positivo, massa e média são nulas
(nunca R$ 0,00). UF e Brasil somam vínculos, massa e `n_rem_dez` dos municípios; nunca média de médias. Cada município é
conciliado com o gold: vínculos e `n_rem_dez` iguais; massa igual a `round(massa_dez * 100)` com tolerância de no máximo
2 centavos (ruído de ponto flutuante do gold legado; o maior desvio fica no índice) e qualquer diferença maior interrompe
a geração.

Antes de publicar, concilie a entrada `fontes.rais_perfis` do manifesto candidato com o **manifesto remoto mais
recente**, preservando as demais fontes. A entrada da versão 2 tem `versao: 2`, `arquivos:
"gold/trabalho/perfis_v2/ano={ano}.parquet"`, `indice`, a documentação dos campos e, quando o manifesto de partida já
tinha a versão 1, `fallback_v1` (anos e caminhos de `gold/trabalho/perfis`, para os anos que a versão 2 não cobre).
Envie apenas o novo diretório `gold/trabalho/perfis_v2` (Parquet e índice); o manifesto vai por último, depois da
conferência dos arquivos remotos; não apague a versão 1. `gold.fonte_trabalho` prefere a versão 2 validada e, sem ela,
preserva a versão 1 nas regenerações do manifesto.

### Saúde (SIM, SINASC e população da SVS/MS)

Painel próprio em `/datasus` (o `/saude` das finanças é o SIOPS). Microdados públicos do DATASUS
(`ftp.datasus.gov.br/dissemin/publicos`), no HD externo.

A visão geral abre com população, nascimentos, internações e leitos SUS, e apresenta
os 48 indicadores em oito temas. A busca por nome ou assunto filtra os números já
carregados; o resumo CSV/Excel inclui todos os indicadores, com ano efetivo, unidade,
numerador, denominador e condição do dado. Proporções são exportadas em 0–100 (%).
Os gráficos do fim são montados ao chegar à seção. APS, ICSAP, vacinação, financiamento
federal e produção ambulatorial têm atalhos que preservam território e ano.
Esta interface usa os arquivos de Saúde existentes e mantém o custo inicial do motor
de consultas; ampliar os cartões não exige novos Parquet nem alterações no manifesto.

| | |
|---|---|
| Download | `pipeline/saude_baixar.py`: os .dbc de SIM, SINASC, SIH, CNES, SINAN, CIHA, SISCAN, SISPRENATAL, Oncologia e RESP, mais a população do IBGE/SVS, em `E:/finbra/brutos/saude` (mesma estrutura do FTP; ~220 GB). Ficam de fora o SIA e o PNI antigo, e as cópias do SIH em XML, DBF e CSV. Retomável |
| Conversão | `pipeline/saude_micro.py`: cada .dbc vira um .parquet com as colunas como texto, em `E:/finbra/micro/saude/dbc`. Precisa do pacote `pyreaddbc` (só no computador local, fora do `requirements.txt`) |
| Totais do painel | `pipeline/saude.py`: `gold/saude/municipios.parquet` (ano × município de residência: população, óbitos por idade, causa e capítulo da CID-10, óbitos fetais e nascidos vivos com peso, gestação, parto, pré-natal e idade da mãe), mais as tabelas de cada fonte; atualiza `sim`, `sinasc` e `populacao_svs` no manifesto |
| Financiamento federal (FNS) | `pipeline/fns_baixar.py` baixa os 24 arquivos anuais "Repasse FAF com população" (2002–2025) do Portal do FNS em `E:/finbra/brutos/fns`, com URL, SHA-256 e data em `_fontes.json`; `pipeline/fns.py candidato` lê os arquivos (CSV em cp1252 ou UTF-8, XLSX em 2025), aplica as regras de destinatário (TP_REPASSE = MUNICIPAL; no DF só a Secretaria e o Fundo de Saúde, pelos três CNPJs documentados, incluindo o histórico 00394700000299 do RAG 2009; inclui Fernando de Noronha, distrito estadual classificado como MUNICIPAL pela fonte), põe duplicidades e valores ambíguos em quarentena e grava `gold/saude/fns_municipios.parquet`, `fns_composicao.parquet` e `fns_anos.parquet` mais o manifesto e a auditoria em `E:/finbra/candidato_fns_20261110` (nunca no gold publicado). `pipeline/testes_fns.py` testa e concilia com os arquivos originais |
| Duplicações evitadas | SIM e SINASC usam os arquivos de cada UF: o do Brasil (DOBR, DNBR) repete os mesmos registros, e DNEX são mães residentes no exterior |
| Abertura sem motor | `python pipeline/saude_abertura.py --base <raiz-com-gold> --saida <pasta-candidata>` empacota, SEM baixar nem recalcular Parquet, as cinco entradas já publicadas (`gold/saude/municipios.parquet`, `gold/saude_educacao.parquet`, `silver/entes.parquet`, `gold/indicadores.parquet` e `gold/ipca.parquet`) em `gold/saude/abertura_<hash>.ndjson` (JSON Lines, uma linha UTF-8 por BR, UF ou ente: a série anual de TODAS as colunas de `saude_serie`, somando BR/UF inclusive os registros sem `cod_ibge` e contando em `municipios` só os que têm código, e o SIOPS `saude_hab`/`saude_proprios_hab` já em reais do ano-base do IPCA: ente como em `se_ente`, UF e Brasil só dos municípios, soma ÷ soma como em `se_grupo`; null e zero distintos; o DF tem a saúde em `5300108` e o SIOPS no ente `53`) e `gold/saude/abertura_indice_<hash>.json` (colunas, cadastro idêntico à rota `entes`, `gerado_em` e o tamanho em bytes UTF-8 de cada linha, de onde saem os offsets), mais uma CÓPIA do manifesto com `aberturas.saude` (ponteiro técnico, não é fonte; as 33 fontes e a abertura do Clima são preservadas) e `gerado_em` novo. Antes de gravar, o script confere TUDO contra a origem por outro caminho (soma em Python; ente exato, UF/Brasil com tolerância de 1e-9) e valida os destinos como o do clima. Com o pacote, `/datasus` mostra os 48 indicadores, as contagens e o SIOPS SEM DuckDB-WASM e sem os arquivos financeiros: contexto (`saude_meta` e `saude_entes`), `saude_colunas`, `saude_serie` e `saude_siops` saem do índice e de UM Range de 24 a 42 KB por recorte; rankings, APS, vacinação, FNS, educação e exportações que dependem do motor seguem sob demanda e iguais. **Regerar POR ÚLTIMO:** o ponteiro vale só para o `gerado_em` do manifesto que o contém; depois de QUALQUER publicação que renove o manifesto (SICONFI, saúde, clima, FNS…), rode `saude_abertura.py` de novo sobre a base final, senão o site volta ao motor (mais lento, resultado igual). **Publicar:** suba só os dois objetos novos (`abertura_*.ndjson`, ~140 MB só no R2, e `abertura_indice_*.json`) e, por último, o `gold/manifesto.json` da pasta candidata. **Sem pacote** (ponteiro ausente, outro `gerado_em`, versão, hash, índice ou trecho inválido, resposta que não seja 206) o site cai com segurança no motor. Testes: `py pipeline/testes_saude_abertura.py [--real <base>]`, `npm run test:saude-abertura` em `web/` (com `SAUDE_ABERTURA_CANDIDATO=<pasta>` lê todos os grupos do pacote real) e o bloco "abertura rápida da saúde" de `consultas.test.ts` (com `SAUDE_ABERTURA_CANDIDATO`, compara o pacote com as rotas do motor) |

### Gestão pública (MUNIC e ESTADIC, do IBGE)

Painel próprio em `/munic` (painel automático) e `/munic/perguntas` (explorador de uma pergunta), sem nenhum filtro dos outros painéis (o `ano` ali é a edição). Pesquisas do IBGE respondidas pelas
prefeituras (MUNIC, 17 edições com base por município: 2004–2024, sem 2003, 2007, 2010, 2016 e 2022) e pelos governos
estaduais (ESTADIC, 10 edições: 2012–2024). Só o bloco de recursos humanos se repete em todas as edições; os demais temas rodam.

| | |
|---|---|
| Download | `E:/finbra/brutos/munic` (de `ftp.ibge.gov.br/Perfil_Municipios/`) e `E:/finbra/brutos/estadic` (de `ftp.ibge.gov.br/Perfil_Estados/`): planilhas largas, `.xls` até 2017 e `.xlsx` depois. As tabelas de 2001 e 2002 não têm base por município e não são lidas |
| Processamento | `pipeline/munic.py` (com `pipeline/leitor_planilha.py`; precisa do `xlrd` para os `.xls`): `gold/munic/respostas.parquet` (pesquisa, edição, território, variável, resposta; só o que foi respondido), `catalogo.parquet` (enunciado completo de cada pergunta, do dicionário de cada edição), `agregados.parquet` (Brasil, UF e faixa de porte), `territorio.parquet` e `comparaveis.parquet` (perguntas de mesmo enunciado em edições diferentes, agrupamento automático) |
| Fica de fora | a aba do prefeito e a estrutura política, nome, e-mail, telefone e endereço, o perfil (sexo, idade, cor ou raça, escolaridade) do titular de cada órgão e as perguntas de texto livre |
| Respostas sem valor | "Não aplicável", "Não informou", "Recusa" e "-" ficam na base com `valida = false` e fora da base dos percentuais; célula vazia não vira linha (nunca zero) |
| Faixa de porte | uma regra só em todas as edições: a população da edição (SVS/MS do ano mais próximo, ou a que a própria base traz nas recentes) nas faixas do IBGE |

**Painel automático (`/munic`).** A entrada traz 104 indicadores da MUNIC e 67 da ESTADIC (171 no total) em nove blocos: pessoal; transparência e governo
digital; planejamento, legislação e participação; habitação e mobilidade; **educação e saúde**; **cultura e esporte**; **primeira infância e direitos**;
**desenvolvimento rural e trabalho**; e inclusão, políticas setoriais e proteção (que passou a incluir também a segurança pública: conselho comunitário, fundo,
plano, IML e bombeiros na MUNIC; plano, distribuição do efetivo e carreira dos policiais civis na ESTADIC). Os 85 indicadores anteriores (50 + 35) mantêm id,
posição e significado; os 86 novos (54 MUNIC + 32 ESTADIC) são todos de existência de estrutura, norma, serviço ou ação (Sim/Não efetivos), de uma única edição
(2021, 2023 ou 2024, sempre visível no cartão), sem continuidade presumida entre anos e sem o bloco Evento climático RS. Por bloco novo (MUNIC/ESTADIC): educação e saúde 14/8,
cultura e esporte 12/7, primeira infância e direitos 12/8, desenvolvimento rural e trabalho 11/6; inclusão ganhou 5/3. A auditoria de cada indicador novo (campo e
pergunta reais do dicionário, valores válidos, cobertura e descartes) fica em `auditoria_ampliacao.json` da rodada. Todos os indicadores são já calculados,
com índice de blocos, filtro por pesquisa, edição, UF e busca do município pelo nome (sem botão Consultar) e exportação CSV/Excel.
O explorador por pergunta, a evolução entre edições, a ficha do território e a metodologia seguem como exploração avançada
(`/munic/perguntas`, `/munic/evolucao`, `/munic/territorio`, `/munic/metodologia`); links antigos `/munic?var=…` ou `?aba=…`
vão para `/munic/perguntas` com a query e o hash preservados.

| | |
|---|---|
| Curadoria | `web/src/munic_curadoria.ts`: cada indicador aponta para pares exatos pesquisa/edição/variável, com enunciado, aba e tema **exatos** do catálogo (`gold/munic/catalogo.parquet`); nenhuma ligação por código parecido ou texto parecido. `web/testes/consultas.test.ts` confere cada par contra o catálogo e as respostas reais (`DATA_DIR=E:/finbra/data npm test`, bloco "gestão pública: painel automático"). Para incluir um indicador, confira o enunciado e os valores válidos no catálogo e nas respostas **e o campo real no dicionário da planilha oficial**: algumas linhas do catálogo trazem um prefixo de agrupamento que não faz parte da pergunta (ex.: `Mhab16` aparece como "Capacitação dos membros: › Fundo…", mas o campo é "Fundo Municipal de Habitação - existência"); essas ficaram fora da curadoria, e o título de cada cartão repete a pergunta real. Na ampliação, o texto usado é o do campo no dicionário (cabeçalhos de quadro como "Realiza capacitação para os membros:" não são pergunta); só o quadro de equipamentos culturais (biblioteca, museu e cinema, MCUL3901/3902/3909) não traz a frase-mãe no dicionário, e seus três cartões têm contexto explícito (equipamento existente no município, de qualquer natureza; não implica ser da prefeitura); IML e bombeiros têm o cabeçalho literal "Existe no município:" da seção 6.3. Tudo está marcado na auditoria. Os testes de gestão rodam contra o gold publicado ou contra um candidato: `MUNIC_CANDIDATO=<pasta com gold/munic e gold/manifesto.json>` (catálogo, respostas e agregados do candidato; `territorio` e `comparaveis` seguem em `DATA_DIR`; as demais fontes do manifesto não mudam). Sem as variáveis `MREH011…016`, os testes de integração do painel são pulados |
| Edição | modo padrão "Última informação de cada tema": cada indicador aparece na última edição em que a pergunta existe (os temas rodam entre 2021, 2023 e 2024) e **todo cartão e a exportação trazem o ano**. Com uma edição escolhida, só os indicadores daquela edição; os demais ficam como "não disponível nesta edição", sem valor |
| Cálculo | indicador binário: Sim ÷ (Sim + Não), só respostas efetivas; "Não informou", "Recusa", "Não sabe informar" e "–" ficam à parte, fora da base, e quem não respondeu nunca vira "Não". Município ou governo estadual mostra Sim, Não ou sem resposta; Brasil e UF mostram percentual com numerador, denominador e universo. Numérico: soma e média só das respostas válidas, com a cobertura (o 0 registrado é valor; ausência é ausência). Categoria válida fora do previsto na curadoria impede o percentual |
| Pessoal | seis categorias da administração **direta** (`M/EREH011…016` em 2024, `M/EREH0111…0116` em 2023 e 2021; o dicionário oficial chama 2024 de 0111…0116, mas os cabeçalhos das planilhas são 011…016, e `pipeline/munic.py` tem o alias estrito) e seis da **indireta** (`M/EREH031…036`, 2024) são cartões separados, com nome explícito e contexto: direta e indireta são quadros distintos, e quantidades sem valor válido ficam fora da soma (o cartão não interpreta o "–" do arquivo). Nunca há soma entre as duas nem percentual entre bases de cobertura diferente; cada cartão mostra o número de territórios com valor. As colunas "categóricas" do catálogo com muitas respostas "não aplicável" são lidas pelo agregado (linhas sem `valor_txt`), não pelo `tipo` do catálogo |
| Geografia | MUNIC: Brasil (todas as prefeituras), prefeituras de uma UF ou um município; ESTADIC: conjunto dos governos estaduais ou o governo de uma UF. Parâmetros `pesq`, `ano`, `uf`, `cod`; valor inválido mostra erro e nunca vira Brasil. Percentual municipal e dado do governo estadual não se misturam |
| Rota | `munic_painel` (`web/src/dados.ts`) devolve todos os cartões de uma vez: agregados de Brasil e da UF, as respostas do território (só das variáveis curadas, por edição e variável) e o universo de cada edição. `catalogo` e `territorio` ficam em memória. Com o manifesto atualizado, a leitura usa os arquivos leves descritos abaixo; a ausência deles mantém o caminho completo como alternativa |
| Arquivos leves | `pipeline/munic_painel_dados.py` copia, sem transformação, só as linhas dos pares da curadoria para `gold/munic/painel_respostas.parquet` (ordenado por pesquisa, cod, ano, var) e `painel_agregados.parquet` (pesquisa, corte, grupo, ano, var), com `painel_indice.json` e a fonte opcional `fontes.munic_painel` (`versao: 1`, `pares`, `arquivos`). A rota `munic_painel` usa os arquivos leves **só** quando o manifesto declara a versão 1 e os dois arquivos de caminho fixo e **todos** os pares edição/variável pedidos estão em `pares`; ausente, versão diferente ou par faltando, lê os gold completos (mesmas colunas e linhas; o explorador, a evolução, a ficha e a IA sempre usam os completos). Uma curadoria nova só ganha o atalho depois de regerar os leves. `MUNIC_CANDIDATO` nos testes também lê `painel_*.parquet` e `fontes.munic_painel` do candidato |
| Navegação | no menu lateral da MUNIC só `pesq`, `uf`, `cod` e `ano` válidos acompanham de uma página à outra (aba, var e grupo do explorador não); voltar ao painel só leva o `ano` se for uma edição curada, e ESTADIC com `uf` e sem `cod` abre a ficha do governo dessa UF (código IBGE da UF). Nada disso muda os filtros dos outros painéis |
| Leitura | respostas dos gestores ao IBGE sobre a existência declarada de estruturas, normas e serviços: não medem qualidade e não são nota nem ranking de gestão |

Para gerar os arquivos leves sem escrever no gold de origem: `python pipeline/munic_painel_dados.py --base <raiz-com-gold> --saida <pasta-candidata-separada>`. O gerador valida os pares contra o catálogo e confere contagens e hashes das linhas copiadas. O manifesto candidato só anuncia o atalho enquanto os arquivos de origem e os leves coincidem com o índice; após atualizar a fonte completa ou a curadoria, regenere e confira o candidato antes de publicar.

"Pergunte aos dados" (`/ia`) tem o painel `munic`: a seção das instruções está em `worker/src/sistema_munic.js` e as tabelas
(`munic_catalogo`, `munic_territorio`, `munic_comparaveis` em memória; `munic_agregados` e `munic_respostas` lidas por Range)
são preparadas no navegador só quando uma consulta as usa (`tabelasIaMunic` em `web/src/dados.ts`).

### Clima (chuva do CHIRPS; temperatura e outras variáveis do ERA5-Land; por município e mês)

Painel próprio em `/clima` (Visão geral, Rankings e Metodologia), sem filtros dos outros painéis. A Visão geral abre sozinha com as
SEIS medidas do recorte (Brasil, UF ou município, com busca pelo nome), cada uma contra o habitual de 1991–2020: chuva, temperatura
do ar, umidade do ar (ponto de orvalho), umidade do solo, evaporação e radiação solar. Abaixo dos cartões: o ano em curso à parte
(parcial, só contra a normal dos mesmos meses), a chuva acumulada em 3, 6 e 12 meses (só com todos os meses) e o detalhe da medida
escolhida no cartão (série anual com as lacunas no eixo, mês a mês, mapa de calor ano × mês e exportação CSV/Excel). O histórico
é carregado ao chegar nessa seção ou ao selecionar uma medida/ano, sem travar os seis cartões iniciais. `variavel`,
`uf`, `cod` e `ano` ficam no endereço e acompanham o menu, as trocas de medida e o link do ranking; valor inválido ou sem cobertura
vira aviso (Fernando de Noronha, 2605459, é o único município sem dado: o painel não mostra a UF no lugar dele). Chuva mensal
do CHIRPS v3 (Climate Hazards Center, grade de 0,05°, 1981 em diante); temperatura, ponto de orvalho, umidade do solo,
evaporação total e radiação solar do ERA5-Land (Copernicus/ECMWF, grade de 0,1°; baixado de 1950 em diante e publicado de 1979 em diante, porque antes disso a série nacional dá saltos sem sentido físico), todas agregadas
por município.

| | |
|---|---|
| Download CHIRPS | `python pipeline/clima_baixar.py` grava em `E:/finbra/brutos/clima` (`chirps/`, 549 arquivos de ~4 MB, e `malha/`, a malha municipal do IBGE 2022). O servidor do CHC responde 429 com muitas conexões: o script usa 2 e retoma de onde parou. Arquivo antigo com o tamanho certo é pulado; os últimos 6 meses (preliminares) também são conferidos pelo Last-Modified/ETag guardados em `AAAA.MM.tif.meta.json`; o novo só entra se for um TIFF do tamanho anunciado e o anterior fica em `.anterior` |
| Download ERA5-Land | `python pipeline/clima_era5.py [mensal] [diario]` grava em `E:/finbra/brutos/clima/era5/` (`mensal/AAAA.nc` e, em `diario/`, as pastas `media`, `tmax` e `tmin`; a `media` vem em ZIP de NetCDF apesar da extensão). Precisa de conta no Climate Data Store com a licença do ERA5-Land aceita e de `CDSAPI_URL` e `CDSAPI_KEY` no `.env` (só o código da chave, sem `key:`). O CDS rejeita pedidos que chegam juntos: o script espaça os envios em 30 s. Cada `.nc` tem um registro `.nc.json` (identidade do pedido, tamanho, SHA-256, variáveis e meses): o pedido que mudou, o arquivo que não bate com o registro (truncado ou alterado) ou o período aberto (últimos 4 meses e o ano em curso) é baixado de novo para `.nc.novo` e validado POR VARIÁVEL e POR DATA (todos os membros NetCDF do ZIP; todas as variáveis pedidas, com os nomes curtos ou longos do CDS; todas as datas fechadas do pedido, pelo calendário; mesma grade; nenhuma data a menos que o arquivo atual). O atual nunca é movido antes: o backup `.nc.anterior-AAAAMMDD` é uma cópia e a instalação é um único `os.replace`; se a validação, o download ou a troca falharem, o atual fica intacto. No ano corrente o mensal nunca pede meses futuros: tenta do último mês encerrado para trás (o CDS recusa o que ainda não publicou) e só aceita uma ampliação válida; não há arquivos `AAAA-MM.nc`. A validação lê só as coordenadas, não os arrays. O diário (estatísticas diárias de temperatura, orvalho, umidade do solo e vento, fuso de Brasília) fica só em arquivos, sem painel |
| Processamento | `pipeline/clima.py chirps` e `pipeline/clima.py era5` (precisam de `rasterio`, `geopandas` e `xarray`) rasterizam a malha numa grade 5 vezes mais fina e ponderam cada pixel pela fração do município; `pipeline/clima.py gold [--saida PASTA]` confere os DOIS silver (ambos presentes, seis variáveis, sem duplicatas, nulos nem meses defeituosos), gera `gold/clima/` (`mensal`, `anual`, `normal`, `agregado`, `territorio`, `catalogo`) num diretório de preparo, lê de volta e só então troca os arquivos e o manifesto (`fontes.clima`). Com `--saida`, grava só na pasta candidata (o gold real não é tocado). Unidades finais: °C, % de umidade do solo (0–7 cm), mm por mês de evaporação e W/m² de radiação. A evaporação potencial do ERA5-Land é baixada, mas não publicada: passa de 50 mm/dia na seca do Cerrado |
| Resumo leve | `python pipeline/clima_painel.py --base <raiz-com-gold> --saida <pasta-candidata>` gera `gold/clima/painel.parquet` (uma linha por BR/UF/município × variável: último ano completo, normal, anomalia, anos sem total, ano em curso e acumulados de chuva de 3, 6 e 12 meses) sem recalcular o gold; a base é só leitura e a saída não pode estar nela. Grava também o índice (`painel_indice.json`) e uma cópia do manifesto com `fontes.clima.painel`. A regra é `web/src/clima_painel.sql`, a mesma que o site usa para calcular o resumo quando o arquivo leve não existe (campo ausente, versão ou último mês diferentes, arquivo ilegível). `clima.py gold` reescreve `fontes.clima` sem o campo `painel`: gere o resumo de novo depois |
| Abertura sem motor | `python pipeline/clima_abertura.py --base <raiz-com-gold> --saida <pasta-candidata>` empacota o `painel.parquet` JÁ publicado (sem recalcular nada) em `gold/clima/abertura_<hash>.ndjson` (JSON Lines: uma linha por BR/UF/município com as seis linhas do resumo; nulo continua nulo e zero real continua zero) e `gold/clima/abertura_indice_<hash>.json` (territórios, catálogo e o tamanho em bytes UTF-8 de cada linha, de onde saem os offsets), mais uma cópia do manifesto com `fontes.clima.abertura` e `gerado_em` novo. Os nomes levam o hash e são imutáveis. A base é só leitura; antes de qualquer `mkdir` ou escrita o script valida os destinos finais e os temporários (exclusivos, sorteados). Com o pacote, `/clima` mostra os seis cartões, os acumulados e a busca de município SEM iniciar o DuckDB-WASM e sem baixar arquivos financeiros: o navegador lê o manifesto, o índice e UM Range de poucos KB do recorte. O motor só entra quando se pede o que depende dele (histórico ao rolar, medida ou ano no endereço, rankings, exportações CSV/Excel), que seguem completos e iguais. O JavaScript inicial do site continua existindo; o que muda é o WASM e os Parquet não precederem os números (não há tempo prometido: meça no navegador). **Regerar:** depois de `clima.py gold` e de `clima_painel.py` (o pacote exige o `painel.parquet` que o manifesto anuncia, com o mesmo hash e o mesmo último mês), rode `clima_abertura.py`. **Publicar:** suba SÓ os dois objetos novos (`abertura_*.ndjson` e `abertura_indice_*.json`) e, por último, o `gold/manifesto.json` da pasta candidata. **Sem pacote** (campo ausente, versão, último mês ou hash divergentes, índice ou trecho inválido, resposta que não seja 206) o site cai com segurança no caminho antigo, mais lento: inicia o motor e calcula o resumo como antes, sem dados inventados; `clima.py gold` apaga o campo `abertura` do manifesto, então gere de novo |
| Regras | anos só com os 12 meses; normal 1991–2020 (mínimo de 25 anos); Brasil e UF ponderados pela área; município sem pixel com dado fica sem linha. No ERA5-Land, que só tem pixels de terra, o município sem pixel próprio usa o pixel de terra mais próximo se estiver a até 0,25°. Fernando de Noronha é o único município sem dado (os dois municípios chamados Trindade têm). Setembro/2022 a fevereiro/2024 de evaporação e radiação ficam de fora: o ECMWF documenta o defeito do produto mensal e não o republicará; a recuperação oficial (produto mensal por hora do dia às 00h, só `e` e `ssrd`) é feita à parte, sem mudar o MENSAL global |
| R2 | para subir só o clima, use uma pasta temporária com `gold/clima` (inclusive `painel.parquet`) e o manifesto e `r2.py enviar --raiz <pasta> --camadas gold` (o `enviar` normal sobe tudo o que mudou; nunca use `--limpar` com `--raiz`) |
| Testes | `py pipeline/testes_clima_painel.py`, `py pipeline/testes_clima_coleta.py` e `py pipeline/testes_clima_gold.py` (dados sintéticos em pasta temporária, sem CDS nem E:); no site, `py pipeline/testes_clima_abertura.py [--real <base>]` (pacote de abertura, com links e junções), `web/testes/clima_abertura.test.ts` (leitura por Range, guardas e fallback; com `CLIMA_ABERTURA_CANDIDATO=<pasta>` confere todos os grupos do pacote real), `web/testes/clima.test.ts` (funções puras) e o bloco "painel de clima" de `consultas.test.ts` (com `CLIMA_CANDIDATO=<pasta>` compara o arquivo leve com o cálculo pelos gold) |

"Pergunte aos dados" (`/ia`) tem o painel `clima`: a seção das instruções está em `worker/src/sistema_clima.js` e as tabelas
(`clima_territorio`, `clima_catalogo`, `clima_normal`, `clima_agregado` em memória; `clima_anual` e `clima_mensal` lidas por Range)
são preparadas no navegador só quando uma consulta as usa (`tabelasIaClima` em `web/src/dados.ts`).

## Publicação do site

Workflow **Publicar site** (`.github/workflows/publicar-site.yml`): a cada push na `main` que altere
`web/` ou `worker/` (ou manualmente, em Actions → Publicar site → Run workflow), compila o React e
publica o Worker com `wrangler deploy`.

O Worker (`worker/src/index.js`) entrega os arquivos do site e responde `/dados/*` lendo o bucket
pela ligação `DADOS`, com suporte a `Range`, `HEAD` e `ETag`, e só expõe `silver/` e `gold/`. O site
pede os arquivos como `/dados/v/<versão>/...`, com a versão tirada do `gold/manifesto.json`: o cache
dura 1 dia sem risco de mostrar dados antigos depois de uma atualização.

### Arquivos que o site lê

O navegador faz uma requisição por vez ao R2 (~250 ms cada), então os arquivos são organizados
para cada consulta caber em **um arquivo e poucos blocos**:

| Arquivo | Uso | Como é lido |
|---|---|---|
| `gold/manifesto.json` | exercícios, colunas, base do IPCA, versão dos dados | inteiro, sempre revalidado |
| `silver/entes.parquet`, `gold/indicadores.parquet`, `escopos`, `alertas`, `faixas`, `ipca` | listas, KPIs, rankings, FPM, faixas | inteiros, uma vez, em memória |
| `silver/contas/exercicio=AAAA.parquet` | plano de contas de cada ano | inteiro, na primeira vez que o ano é aberto |
| `gold/arvore.parquet` | árvore e séries de UF e Brasil | por Range (ordenado por escopo, conta e ano) |
| `gold/entes/uf=XX.parquet` | árvore e séries de um ente (todos os anos) | por Range (ordenado por ente e ano) |
| `gold/lrf.parquet` | indicadores da LRF (páginas de responsabilidade fiscal e IA) | inteiro, só quando pedido |
| `silver/lrf/exercicio=AAAA.parquet` | anexos completos do RREO e do RGF de um ente | por Range (ordenado por ente, relatório e anexo) |

Detalhes do DuckDB-WASM que fazem diferença (em `web/src/dados.ts`):

- `forceFullHTTPReads` vem ligado e baixa cada arquivo inteiro: o site desliga e exige leitura parcial.
- O navegador descarta o `Range` em requisições `HEAD`; por isso o Worker e o Vite respondem `206` a
  qualquer `HEAD`, que é o que o DuckDB exige para ler por partes.
- `?` numa URL é curinga para o DuckDB: a versão vai no caminho, não na query string.
- Parâmetros vindos do JavaScript são decimais: `cod_ibge = $ente::INTEGER` mantém o filtro nos
  metadados do Parquet (sem o cast, ele lê o arquivo todo).

Um arquivo removido localmente pode ser apagado do bucket com
`py pipeline/r2.py enviar --camadas gold --limpar`.

### Versão em inglês

O botão **English** no topo traduz o site inteiro; a escolha fica guardada no navegador.

- Textos da interface: cada um é escrito com as duas versões, `t('Receita bruta', 'Gross revenue')`
  (`web/src/idioma.ts`). Números passam a usar o formato inglês (`R$ 12.10 bn`).
- Nomes das contas: o Tesouro só publica o plano de contas em português. A tradução fica em
  `web/src/traducoes/contas.en.json` (descrição em português → inglês), que o navegador só baixa
  ao escolher o inglês. Colunas dos anexos, motivos de alerta e nomes de testes ficam em `TERMOS`,
  no mesmo `idioma.ts`.
- Conta nova sem tradução aparece em português. Depois de uma atualização dos dados, rode
  `py pipeline/contas_sem_traducao.py` para listar as que faltam e acrescente-as ao JSON.

### Perguntas com IA (página /ia)

Campo de perguntas em linguagem natural, só para e-mails autorizados.

1. O navegador envia a pergunta ao Worker (`/api/ia`, `worker/src/ia.js`), protegido pelo
   Cloudflare Access. O Worker confere o token do Access (`worker/src/acesso.js`) e o limite de
   **50 perguntas por pessoa e por dia** (horário de Brasília; contagem no R2, em `ia/uso/`, que
   não é servido em `/dados/`). Cada pergunta leva o **contexto da página**: território e ano dos
   filtros globais (`?uf=`, `?ente=`, `?ano=`), com os **códigos do território em cada formato das tabelas**,
   e o **modo de resposta**, escolhido junto ao campo e guardado no navegador: *Resposta rápida* (o
   essencial) ou *Análise para pesquisa* (recorte, tabelas completas, análise, metodologia e fontes). A
   pergunta prevalece; sem território, a IA responde para o Brasil e avisa, ou pede esclarecimento. O ano de
   referência vai com as fontes que têm e não têm dado nele (o seletor inclui o ano corrente, que só o Novo CAGED
   cobre, até o último mês). O quadro "Dados disponíveis" sai do manifesto: RAIS, Novo CAGED, DCA, PIB municipal,
   Bolsa Família e INSS, SIOPE, SIOPS e a LRF (anunciada só quando publicada).
   Sem login, com a sessão expirada ou com e-mail fora de `IA_EMAILS`, o Worker responde com o motivo (401
   `sem_login`/`expirado`, 403 `nao_autorizado`) e a página mostra a mensagem de cada caso; "Entrar" passa pelo
   Access e volta para o mesmo endereço (`/api/ia/entrar?volta=/ia?...`, só caminhos de `/ia`), com território,
   ano e painéis, e a pergunta fica guardada no campo (sessão do navegador).
2. O Worker chama o Claude (SDK oficial `@anthropic-ai/sdk`) com o esquema das tabelas e as regras de cada
   painel e com os anos e a cobertura lidos do manifesto.
3. O Claude pede consultas SQL (ferramenta `consultar`) e acha lugares citados pelo nome com a ferramenta
   `localizar` (cadastro de entes, `web/src/ia_territorio.ts`). Antes de rodar, o navegador confere que a
   consulta é somente leitura (`validarSql`) e que os **códigos de município e UF estão no formato da tabela**
   (`conferirCodigos`: `cod_ibge` de 7 dígitos nas tabelas `trab_*` e nas finanças, `municipio` de 6 dígitos
   só em `rais_mun`/`rais_vinculos`; sem busca por pedaço do código ou LIKE no nome). O que não passa volta
   ao modelo como consulta "bloqueada", com o código certo. As consultas rodam no DuckDB numa conexão própria,
   canceláveis, e voltam com um identificador (C1, C2…).
4. No fim, o Claude chama a ferramenta `responder` com a resposta estruturada (conclusão, até 4 números
   destacados com o período de cada um, explicação ou análise, leituras com as colunas que as sustentam,
   hipóteses, ressalvas, recorte com período solicitado e utilizado, metodologia, **tabelas**, gráficos e
   perguntas para aprofundar). As **tabelas** são montadas pela página com o resultado das consultas
   (`web/src/ia_tabelas.ts`): o modelo só diz a consulta e a forma (série por período, comparação entre dois
   períodos ou tabela simples) e os períodos pedidos; totais, variações absolutas e percentuais, participações
   e diferenças em pontos percentuais são calculados ali, por regras fixas. Ausência não é zero: período
   pedido sem dados fica "indisp." (com a cobertura da fonte na nota), grupo sem linha fica "s/ reg.", total
   com grupo faltando não é calculado e variação sobre base zero, negativa ou ausente fica "n.c.".
   **Antes de mostrar**, a página confere a resposta (`revisarResposta`, em `web/src/ia.ts`) e devolve ao
   modelo, até duas vezes: destaque que não está na tabela citada, tabela ou gráfico que não podem ser
   montados, tabela ausente quando a pergunta a pede (tabela, série, comparação, ranking, distribuição,
   valores e variações) ou no modo pesquisa, anos pedidos trocados por outros ("em 2011 e 2021" exige os dois
   anos; "de 2011 a 2021", todos), ano pedido indisponível sem aviso na conclusão, título de gráfico com anos
   que ele não mostra, leitura sem colunas de apoio, hipóteses numa pergunta que não pede explicações e
   comparação de anos da RAIS que atravessa a quebra de 2022–2023 sem dizer isso na conclusão, texto com
   caractere de controle no lugar de letra acentuada, tabela municipal pedida e não entregue e tabela principal
   montada com só parte do resultado. Outro recorte
   (ex.: os anos disponíveis) só entra como tabela "alternativa", marcada como tal.
5. A resposta mostra as **notas metodológicas verificadas** (`web/src/ia_notas.ts`: texto, documento, trecho
   literal e data de conferência; quebras da RAIS em 2022 e 2023 pelas notas técnicas do MTE) junto aos
   números e marca o ano da quebra nos gráficos. Período, território e fontes vêm das consultas, não do
   texto do modelo; números, competências (set/2025), códigos e reais seguem `web/src/ia_formato.ts`, igual na
   tela, no PDF e na cópia. Na resposta rápida: conclusão, destaques, tabelas (quando pedidas), um gráfico e as
   ressalvas; o resto fica em "Detalhes da análise". Na análise para pesquisa: recorte da análise, tabelas,
   gráficos, análise dos resultados, metodologia e fontes, e os detalhes para reprodução (parâmetros, versão
   das bases e SQL das consultas usadas). O recorte lista os **códigos de CBO e CNAE lidos do SQL executado**
   (`codigosDoSql`), para o descrito não divergir do executado. Cada tabela tem cópia para o Word e o Excel (HTML
   e tabulações), CSV e Excel (números como números, com unidade, fonte, notas e legenda); a tela pagina e
   carrega até 2.000 linhas por consulta, e a exportação de uma tabela maior roda a consulta de novo e leva todas
   (até 200 mil).
6. As consultas, o SQL, as tabelas e as revisões ficam em "Como chegamos aqui" (consulta sem resultado,
   recusada, refeita e usada na resposta), com exportação em CSV e Excel. A conversa inteira sai em PDF ou
   Excel, cada resposta no modo em que foi feita (tabelas e gráficos numerados, cabeçalho repetido nas
   tabelas longas, fontes por extenso, sem identificadores internos), opcionalmente com o **apêndice de
   reprodução** (SQL e histórico de todas as consultas).

O site usa só o Haiku (o Sonnet foi retirado por custo; não há seletor de modelo). `modelo` no corpo do pedido
só aceita `haiku` (o padrão); qualquer outro valor é recusado com 400. O ID fica no servidor (`ESCOLHAS` em
`worker/src/ia.js`) e pode ser trocado sem mexer na página por `IA_MODELO_HAIKU` (variável do Worker ou
`worker/.dev.vars`). Não há troca automática de modelo: se o escolhido falhar, a pergunta volta ao campo e a
pessoa decide. Cada chamada devolve o modelo que respondeu e os tokens (`modelo`, `uso`); a resposta guarda o
modelo efetivo e a soma das chamadas (detalhes, JSON, Excel e PDF), e as conversas antigas mostram "Modelo não
registrado". O Haiku não tem modelo reserva: se ele recusar um pedido por política de segurança, a página avisa.

Testes: `npm test` em `worker/` (forma do histórico, esquemas estritos das ferramentas, instruções por painel)
e em `web/` (inclui o ciclo da conversa com um Worker simulado e as regressões da conversa sobre Andirá/PR:
código municipal no formato errado, gráfico com colunas inexistentes, competências, quebra de série). Com o
Worker local ligado, `IA_E2E=1 npm test` em `web/` faz perguntas de verdade (gasta perguntas do dia) e exige
que os números destacados estejam nas tabelas citadas; `IA_ANDIRA=1` acrescenta as três perguntas de Andirá
(`IA_GRAVAR=arquivo.json` guarda as respostas do modelo para repetir a conversa sem custo); `IA_CARNE=1` faz o
caso de validação das tabelas (vínculos da cadeia da carne por subsistema, "em 2011 e 2021" nos dois modos e
"de 2009 a 2021", em que 2009 não está na RAIS do painel). Só a ferramenta `responder` usa o modo estrito e os
esquemas não têm `enum`: com as tabelas, a gramática estrita passava do limite da API ("compiled grammar is too
large"). Como ainda passa em alguns pedidos, o Worker repete o pedido recusado por isso sem modo estrito; a
página normaliza e confere a resposta do mesmo jeito (`lerResposta`, `revisarResposta`).

**Auditoria com perguntas de pesquisa.** `IA_AUDITORIA=arquivo.json npm test` em `web/` (Worker local ligado;
`IA_AUDITORIA_SO=A,C` para algumas) faz as cinco perguntas de referência (dependência do FPM em Goiás,
enfermeiros por sexo, CAGED em Goiás em 2026, SIOPS × DCA em Goiânia, PIB per capita × remuneração) e guarda
pergunta, contexto, modo, SQL, resultados e resposta. `py pipeline/auditoria_ia.py --saida referencia.json
--plataforma arquivo.json --relatorio comparacao.md` recalcula os mesmos números nas camadas de origem (DCA conta
a conta com os códigos do FPM de cada ementário, microdados da RAIS, movimentações do CAGED, SIOPS como veio do
TABNET, PIB do IBGE), sem as tabelas da IA, e compara: confere, divergente ou não apresentado.

**Confiabilidade (variável pedida, unidades, estatística).** O catálogo `web/src/ia_catalogo.ts` diz a unidade, a
definição e a fonte das colunas e os conceitos que a página confere (Função 04, despesa com pessoal, despesas e
receitas correntes, FPM, PIB per capita, vínculos da prefeitura): a resposta que troca a variável pedida por outra
volta ao modelo (`revisarMetodo` em `web/src/ia.ts`), assim como p-valores sem regressão da página, controles
apresentados como prova de causa, deflator montado à mão ou invertido (use `ipca.fator_real`), números formatados
como texto no SQL e sugestões como "outras capitais de Goiás". A consulta declara a unidade de cada coluna
(`colunas` em "consultar"); a regressão (`regressao`) é estimada pela página por MQO, com erro-padrão clássico ou
HC1 e t de Student (`web/src/ia_estatistica.ts`, conferida com o conjunto I de Anscombe). Os selos dos números dizem
"localizado em C1", "calculado pela página" ou "valor oficial (IBGE…)" (coluna que reproduz a publicação sem
transformação), e "confere com C3" quando o mesmo número sai de outra tabela (o que não exclui erro comum ao
processamento). Junções e amostra são contadas pela página (`verificacao` em "consultar", `web/src/ia_verificacao.ts`):
chave do resultado única ou repetida, cardinalidade, registros sem par com exemplos e quantos entes sobram a cada
filtro; cruzar fontes diferentes sem essa verificação, chave repetida, junção N:N ou perdas não mencionadas voltam ao
modelo. O significado dos nulos de cada coluna pode ser declarado (não se aplica, denominador inválido, suprimido,
não calculado), e a exportação leva a ficha das colunas do catálogo (definição, fonte, cobertura, filtros e
classificação). Cenários de
aceitação com o modelo: `IA_CENARIOS=1 IA_CENARIOS_DIR=pasta npm test` em `web/` (Worker local ligado), um JSON por
cenário (A: vínculos de Goiás e grandes setores; B: receitas correntes de Goiânia nominais, reais e per capita; C: PIB
de 2025 não publicado; D: FPM per capita × administração pública por mil habitantes; E: regressão com a Função 04 e
pedido de prova de causa), com as consultas, a revisão e o tempo por etapa.

**Histórico de conversas (na conta e no navegador).** A lateral da aba da IA (`web/src/components/HistoricoIa.tsx`) tem
"Nova conversa", busca (título, perguntas e conclusões) e as conversas anteriores, com renomear, exportar e
excluir; no celular, fica recolhida. Cada conversa é gravada inteira (`web/src/ia_historico.ts`) ao fim de cada
resposta, mesmo se a pessoa já saiu da página: as mensagens trocadas
com o modelo (com os resultados das ferramentas, que ele relê no seguimento), os resultados das consultas, o
contexto de cada pergunta (painéis, território, ano, modo), a versão dos dados (`manifesto.geradoEm`) e o
catálogo das fontes dessa versão, além das fontes, notas e códigos como saíram na resposta. Reabrir
(`/ia?conversa=<uuid>`) não roda consultas nem chama a IA; a página volta ao recorte da última pergunta, e o
seguimento ("agora por habitante", "esses mesmos municípios") tem o mesmo histórico que tinha antes.

- **Com login**, a conversa vai para a conta, no R2, pelas rotas `/api/ia/conversas` do Worker
  (`worker/src/conversas.js`, atrás do mesmo Access): `ia/conversas/<SHA-256 do e-mail>/<id>.json` e um
  `indice.json` com os resumos da lista e da busca. Cada pessoa só lista e abre as próprias conversas (a pasta
  vem do e-mail do token, nunca do pedido), e o endereço abre a conversa em qualquer computador com o mesmo
  login. Vale a última gravação (a mesma conversa continuada em dois computadores), e excluir apaga do servidor
  de vez. Uma cópia fica no IndexedDB do navegador: a lista abre rápido, e, sem resposta do servidor, a página
  mostra a cópia com um aviso; o que for gravado nesse meio-tempo fica pendente e vai para a conta na próxima
  vez que a lista carregar. A atualização dos dados (`r2.py enviar --limpar`) só apaga dentro de `bronze/`,
  `silver/` e `gold/`, longe de `ia/`.
- **Sem login**, a conversa fica só no IndexedDB do navegador, e o endereço só funciona nele. Com login, essas
  conversas aparecem marcadas "só neste navegador", com "Levar para a minha conta"; uma delas continuada com
  login passa sozinha para a conta. As cópias de uma conta não aparecem para quem está sem login.

Para levar uma conversa a outro lugar sem conta, "Exportar conversa (JSON)" e "Importar conversa" (formato
`lapam-ia-conversa`, versão 1, o mesmo da gravação). Com dados publicados depois
da conversa, a página avisa e oferece uma **nova versão**: as consultas rodam de novo no navegador (sem IA, sem
gastar o limite), a original fica como estava e cada resposta da versão nova diz que o texto da IA não foi
regenerado; refazer a pergunta com a IA gasta o limite. Exportações de uma resposta com dados de outra versão
levam as linhas guardadas, sem refazer a consulta. Falhas de gravação (sem espaço, bloqueio) aparecem na página,
com "Tentar salvar de novo" e a exportação em JSON. Sem login, limpar os dados do navegador apaga o histórico.

Configuração (uma vez):

- Chave da Anthropic, como segredo do Worker: `cd worker; npx wrangler secret put ANTHROPIC_API_KEY`.
- Cloudflare Access (Zero Trust → Access → Applications → Self-hosted): aplicação no domínio do
  site com o caminho `api/ia`, e política *Allow* com a lista de e-mails. Copie o
  *Application Audience (AUD) Tag* e o domínio da equipe (`<equipe>.cloudflareaccess.com`) para
  `ACCESS_AUD` e `ACCESS_TEAM`, em `vars` do `worker/wrangler.jsonc`.
- Opcional: `IA_EMAILS` (lista separada por vírgulas), que o Worker confere além do Access.

Desenvolvimento local: crie `worker/.dev.vars` (fora do git) com `ANTHROPIC_API_KEY=...` e
`IA_DEV_EMAIL=seu@email`. Depois rode `npx wrangler dev` em `worker/` (porta 8787) e `npm run dev` em `web/`;
o Vite repassa `/api` ao Worker.

**Uma IA para todos os painéis.** A aba "Pergunte aos dados" (`/ia`) escolhe os painéis que entram na
conversa (`?paineis=financas,trabalho,saude`; nenhum = todos; vinda de uma área, abre com o painel dela). O Worker junta as instruções em
`worker/src/sistema_geral.js`: introdução comum, a seção de cada painel marcado (`sistema.js` para finanças,
`sistema_trabalho.js` para RAIS e CAGED, `sistema_saude.js` para SIM, SINASC e população da SVS/MS), as regras
de cruzamento dos painéis marcados (códigos de município de 7 e 6 dígitos, anos, DF, população de cada fonte)
quando há mais de um, e o jeito de responder. Painel novo: crie a sua seção, acrescente-a a `PAINEIS` e às
regras de cruzamento que valem para ele. A saúde entra na IA como uma tabela só, `saude_municipios`
(`gold/saude/municipios.parquet`, a mesma do painel), com as fórmulas dos indicadores de `saude_comum.ts`.
As tabelas do mercado de trabalho são preparadas em `tabelasIaTrabalho` (`web/src/dados.ts`): as séries do
painel (`trab_*`, com a visão `trab_grandes_setores`, os seis grandes setores em linhas), as tabelas somadas `rais_uf` e `rais_mun` (de `gold/trabalho/cubo_*`) e, quando publicados, os
microdados `rais_vinculos` (um arquivo por ano e UF, listados em `silver/trabalho/micro/indice.json`). Para a
Anthropic vão a pergunta e os resultados das consultas (até 200 linhas), nunca os arquivos. No Worker local
(`wrangler dev`), que não tem o manifesto do R2, vale o manifesto enviado pelo navegador.

## Configuração inicial (uma vez só)

Já feita para o repositório `LAPAM-UFG/finbra-web`. Fica registrada aqui para refazer, se preciso.

**Cloudflare** (conta do laboratório):

1. **R2 → Create bucket:** `lapam-finbra` (localização automática, classe Standard).
2. **R2 → Manage API tokens → Create Account API token:** permissão *Object Read & Write*, só no
   bucket `lapam-finbra`, sem validade. Guarde o *Access Key ID*, o *Secret Access Key* e o
   *Account ID*.
3. **Workers & Pages:** na primeira visita, escolha o subdomínio `*.workers.dev`.
4. **Manage Account → Account API Tokens → Create Token**, modelo *Edit Cloudflare Workers*, na
   conta do laboratório.

**GitHub** (repositório → Settings → Secrets and variables → Actions → *New repository secret*):

| Secret | Valor | Usado por |
|---|---|---|
| `R2_ACCOUNT_ID` | Account ID da Cloudflare | as duas automações |
| `R2_ACCESS_KEY_ID` | Access Key ID do token do R2 | Atualizar dados |
| `R2_SECRET_ACCESS_KEY` | Secret Access Key do token do R2 | Atualizar dados |
| `R2_BUCKET` | `lapam-finbra` | Atualizar dados |
| `CLOUDFLARE_API_TOKEN` | token *Edit Cloudflare Workers* | Publicar site |

Com o `gh` (GitHub CLI) e um `.env` preenchido com essas mesmas variáveis:
`gh secret set -f .env -R LAPAM-UFG/finbra-web`.

**Trocar uma chave** (perdeu, vazou ou alguém saiu do projeto): gere outra no painel da Cloudflare,
apague a antiga e atualize o secret no GitHub e o seu `.env`.

---

## Problemas comuns

| Sintoma | Solução |
|---|---|
| `py` não é reconhecido | Instale o Python marcando *Add python.exe to PATH*, ou use `python`. |
| Erro de certificado SSL ao baixar o PIB do IBGE | O servidor do IBGE não envia o certificado intermediário; o pacote `truststore` resolve no Windows. Se falhar (por exemplo, no Linux da Action), o pipeline mantém o PIB anterior e segue. |
| `npm install` falha com erro de *peer dependencies* | O `web/.npmrc` já liga `legacy-peer-deps`; rode o comando dentro de `web/`. |
| `Port 5180 is already in use` | Outro processo usa a porta. Feche-o ou mude `server.port` em `web/vite.config.ts`. |
| Site local mostra "Não foi possível carregar os dados" | Falta `data/gold/manifesto.json`: baixe do R2 ou rode o `processar.py`. |
| Páginas vazias no local | Confira se o ano e a UF foram extraídos (a amostra do passo 3 só tem o Paraná). |
| Workflow "Publicar site" falha com erro de autenticação | Confira o secret `CLOUDFLARE_API_TOKEN` e se o subdomínio `workers.dev` foi criado. |
| Workflow "Atualizar dados" passou de 6 h | O GitHub interrompe jobs longos; rode manualmente com um ano só por vez. |

---

## Como os dados são tratados

### Camadas

| Camada | Conteúdo | Tamanho (13 anos) | Onde fica |
|---|---|---|---|
| landing | resposta da API por ente e exercício (`ndjson.gz`) | ~1 GB | só local, pode ser apagada |
| bronze | um Parquet por exercício, fiel à API | ~300 MB | R2 |
| silver | colunas padronizadas, árvore de contas, população, PIB, IPCA | ~270 MB | R2, lida pelo site |
| gold | indicadores, árvore agregada por UF/Brasil, entes por UF, alertas, validação, manifesto | ~290 MB | R2, lida pelo site |

### Regras

- **Valor informado em cada nó.** Cada conta mostra o valor que o ente declarou. Nada é calculado
  somando só as contas do último nível, o que preserva contas redutoras (como depreciação) e evita
  perder valores quando o ente detalha só parte de uma conta.
- **Hierarquia pelos segmentos do código.** `1.1.1.2.53` (ITBI) é irmão de `1.1.1.2.50` (IPTU), não
  filho: o 5º segmento tem dois dígitos. Os zeros finais saem da chave, então `1.0.0.0.00.00.00`
  (2013) e `1.0.0.0.00.0.0` (2022) viram a mesma conta.
- **Anexos I-E e I-G** (por função) não têm código: a chave vem do texto (`F04`, `F04.122`; "Demais
  subfunções" vira `F04.999`).
- **Conta-mãe ausente** é criada com a soma das subcontas e aparece marcada como "(soma)".
- **Indicadores que mudaram de código** em 2018 e 2022 (FPM, ICMS, IPVA, IPTU, ISS, ITBI) são
  identificados pela descrição da conta, e só a conta mais alta que casa entra (sem somar conta-mãe
  e subcontas). O FPM aceita a grafia "Participação do Municípios" do ementário (cota de 1% de
  dezembro, 2018–2021). A correspondência por período fica no `manifesto.json` e na página de fontes.
- **UF de estados e DF** vem do código IBGE (a lista de entes da API traz "BR" para eles). No site,
  escolher a UF "DF" mostra o ente Distrito Federal (Brasília não declara como município).
- **Deduções da receita** entram pelo valor absoluto na receita líquida (alguns entes as declaram
  negativas; o teste "sinal das deduções" conta os casos). A árvore mostra os valores como declarados.
- **Intraorçamentárias:** as páginas de despesa por função usam o total exceto intraorçamentárias
  (Anexo I-E) e mostram o valor intra à parte; saúde e educação são % dessa mesma base. As páginas de
  despesas orçamentárias (por natureza, Anexo I-D) usam o total com as intra, como o anexo declara; as
  linhas "Intra" só detalham essa parte e não entram de novo nos totais.
- **Valores reais** usam o IPCA de dezembro a dezembro, na base do último ano completo; o ano
  parcial (ex.: 2026) traz o número de meses no `manifesto.json`.

### Cobertura e tratamento dos agregados

Os agregados (UF, Brasil, faixas, rankings) somam só os entes com dados no domínio: receita (DCA com
receita bruta > 0), despesa (despesa empenhada > 0) ou patrimônio (balanço declarado). A população do
per capita é a desses mesmos entes. `escopos.parquet` guarda, por exercício, escopo e domínio, os entes
com dados, o universo do cadastro, os sem dados e os excluídos.

### Rankings e evolução das posições

Os rankings dos três painéis (finanças, trabalho e saúde) usam uma classificação só, em `web/src/dados.ts`
(rota `ranking_posicoes` e `sqlClassificacao`): a base de cada painel diz, por município e ano, o indicador e o
motivo de ficar fora (`baseFinancas`, `baseTrabalho`, `baseSaude`, com as regras de elegibilidade de cada um);
a classificação dá as posições com empates competitivos (1, 2, 2, 4), a nacional sobre todos os municípios e,
depois, a da UF só entre os do estado. O ranking anual de cada página e a "Evolução da posição" (vista=evolucao)
leem as mesmas posições: o histórico reproduz o ranking de cada ano com os mesmos filtros. Desde 31/10/2026 os
rankings de trabalho e saúde também têm empates competitivos e deixam sem posição quem não tem o valor (antes,
1, 2, 3… na ordem da tabela).

Na evolução: universo anual (os elegíveis de cada ano) ou constante (os mesmos municípios em todos os anos do
período, com as posições recalculadas nessa amostra); variação da posição = posição inicial − posição final
(positiva = ganhou posições); posição relativa = 100 × (N − posição) ÷ (N − 1) (100 = 1º, 0 = último; sem valor
com N = 1); ano sem posição fica em branco, com o motivo. As convenções, o estado na URL e as tabelas exportadas
ficam em `web/src/posicoes.ts`; a tela, em `web/src/components/EvolucaoPosicao.tsx`.

### Duas populações

`indicadores` tem duas populações, com definições diferentes:

| Coluna | O que é | Uso |
|---|---|---|
| `populacao` | a declarada pelo próprio ente na DCA do exercício (SICONFI). Costuma repetir uma estimativa do IBGE de um ou dois anos antes (Goiânia declarou em 2023 a estimativa de 2021, 1.555.626) | per capita das páginas de finanças, faixas populacionais |
| `populacao_ibge` | a de referência do IBGE: a publicação do próprio ano (estimativa de 1º de julho, SIDRA 6579, ou Censo 2010/2022, SIDRA 202/4709); no ano sem publicação (2023), a do ano anterior, como o IBGE faz no PIB per capita. `populacao_ibge_ano` e `populacao_ibge_fonte` dizem qual entrou | per capita da IA e do painel de trabalho, `pib_per_capita` |

Em 2022 e 2023, 3.356 municípios declararam uma população mais de 5% diferente da do IBGE (diferença mediana de 6,6%, porque declararam a estimativa de 2021 em vez do Censo 2022); em 2024 e 2025, cerca de 1.300 a 1.400. `pib_per_capita` é recalculado pelo painel (PIB ÷ `populacao_ibge`; o SIDRA 5938 não publica o per capita) e bate com o IBGE Cidades (Goiânia, 2023: R$ 52.722,02).

`despesa_funcao.parquet`: despesa por função (anexo I-E, funções 01 a 28, exceto intraorçamentárias) nos três estágios; a função 04 (Administração) também está em `indicadores.despesa_administracao`.

A política é única: os totais somam todas as declarações com dados, menos as **inconsistências
objetivas e os erros confirmados**, e só no domínio afetado. Suspeitas estatísticas continuam nos totais,
apenas sinalizadas. A gold guarda também a soma sem nenhuma exclusão (`tratamento = 'declarado'`), usada
para medir o impacto; o site usa `tratamento = 'filtrado'`.

### Validação e sinalizações

`pipeline/validate.py` roda a cada processamento e grava `data/gold/validacao.csv` (resumo com
avaliados, aprovados, reprovados, tolerância e maior divergência) e `validacao_divergencias.csv` (cada
caso reprovado, consultável no site):

- estrutural: as contas de primeiro nível somam o total que o próprio ente declarou;
- estrutural: no balanço, Ativo = Passivo + Patrimônio Líquido;
- informativo: sinal das deduções.

Divergências estruturais de até 1% por grupo são tratadas como da própria declaração; acima disso, o
pipeline para. `pipeline/testes.py` confere as regras da gold (categorias, populações, FPM, ausências).

`data/gold/alertas.parquet` sinaliza receita bruta e despesa empenhada de cada ente-ano:

| Categoria | Regra | Sai dos totais? |
|---|---|---|
| ausente | total nulo ou ≤ 0 na DCA | não é dado: não entra em nenhuma soma |
| suspeita | valor real fora de 1/5 a 5× a mediana real do próprio ente (mín. 5 anos) | não (só sinalizada) |
| inconsistente | > 10× a mediana real **e** acima do PIB municipal do ano | sim, só no domínio |
| validado | revisão manual: atípico legítimo | não |
| confirmado | revisão manual: erro confirmado, com evidência | sim, só no domínio |

Uma suspeita é heurística: pode ser erro ou crescimento legítimo (royalties, receitas extraordinárias),
por isso fica nos totais. Com os dados de 2013–2025, a regra de inconsistência pega 5 ente-anos
(ex.: São João de Meriti declarou R$ 366 bi de receita em 2023; Varginha, R$ 12,9 bi em 2022).
Para registrar uma revisão, acrescente uma linha em `pipeline/alertas_revisados.csv`
(`cod_ibge, exercicio, indicador, categoria, evidencia, fonte, revisado_em`, com categoria `validado`
ou `confirmado`) e rode o `gold.py`. Ao escolher o ente, os valores aparecem como declarados, com aviso.

### Testes

```bash
py pipeline/testes.py      # regras da gold (depois do gold.py)
cd web && npm test         # rotas do site sobre os dados locais (DuckDB-WASM no Node) e funções puras
```

> **Publicação:** o site e os dados mudam juntos. Depois de mudar o formato da gold (como a separação
> por domínio e tratamento), envie os dados ao R2 (`py pipeline/r2.py enviar`) **antes** de publicar
> o código; o site novo não funciona com a gold antiga.

---

## Fontes

- **SICONFI / Tesouro Nacional:** `https://apidatalake.tesouro.gov.br/ords/siconfi/tt/dca`
  ([documentação](https://apidatalake.tesouro.gov.br/docs/siconfi)), limite de 1 requisição por segundo.
- **IBGE:** PIB dos Municípios, tabela SIDRA 5938 (até 2023; setores até 2021).
- **Banco Central:** IPCA mensal, série SGS 433.
- **Portal da Transparência (CGU):** pagamentos do Bolsa Família (até nov/2021), Auxílio Brasil
  (nov/2021–fev/2023) e Novo Bolsa Família (desde mar/2023), arquivos mensais em lote, sem chave
  (`portaldatransparencia.gov.br/download-de-dados/<programa>/AAAAMM`, ~300 MB cada), desde jan/2013.
  `pipeline/familias.py` baixa para uma pasta temporária, soma por município e grava
  `silver/bolsa_familia_mensal/AAAAMM.parquet`; o município vem pelo código SIAFI, convertido ao IBGE por
  `pipeline/siafi_ibge.csv` (nome exato, similaridade revisável ou correspondência manual de municípios
  renomeados). Famílias = NIS distintos pagos em dezembro; valor = soma dos 12 meses do ano.
  Pendente: os arquivos do Auxílio Brasil trazem só o benefício regular, sem o Benefício Extraordinário
  (MP 1.076/2021) que completava o mínimo de R$ 400/R$ 600; por isso o valor anual de 2021 a 2023 fica
  vazio (as famílias estão completas) até haver uma fonte para esse complemento.
- **Ministério da Previdência:** quantidade de benefícios emitidos pelo INSS em dezembro, por município
  do órgão pagador (não são pessoas por residência), em `silver/inss_municipios.parquet`. A série 2013–2025
  inclui os arquivos do [catálogo histórico oficial](https://www.gov.br/previdencia/pt-br/assuntos/previdencia-social/estatisticas-municipais-2000-a-2022),
  recuperados por `previdencia_fontes.py` para 2013–2016 e 2018. O coletor seleciona a folha de quantidade,
  valida ano, colunas e totais, preserva zero e ausência e reavalia lacunas na automação.
- O painel da pesquisa LAPAM (`.dta`) não é usado pelo pipeline nem pelo site.

## Pergunte aos dados: fila, cruzamentos nacionais, valores reais e exportação

- **Assinatura dos blocos de raciocínio:** a assinatura de um bloco `thinking` vale só para a conversa que o produziu; o contexto da página e a compactação mudam o prefixo entre perguntas. O Worker (`semRaciocinioAntigo`) não reenvia o raciocínio das perguntas anteriores (o da pergunta em andamento fica, com os pares `tool_use`/`tool_result`). Se a API ainda recusar por assinatura, há uma única nova tentativa, sem raciocínio, e nunca um laço.
- **Fila de perguntas (`web/src/ia_fila.ts`):** cada pergunta é um item (id, ordem, estado: aguardando, executando, concluída, falhou, cancelada). Uma falha ou cancelamento muda só aquele item; a fila espera a decisão (Tentar de novo / Remover) e as demais seguem na ordem. O rascunho do campo de texto não é tocado. A fila sobrevive a recarregar a página (o que executava volta como "falhou").
- **Escolaridade × porte (`rais_esc_porte`):** `py pipeline/microdados.py --so cubos` gera `gold/trabalho/cubo_esc_porte/ano=AAAA.parquet` (UF × classe CNAE × situação × escolaridade 1–11 × porte 1–10, com contagens, somas de remuneração e de idade). A visão traz `escolaridade_grupo` (H1: 1–4, H2: 5–6, H3: 7–8, H4: 9–11, ignorada). O manifesto lista os anos em `fontes.rais_micro.esc_porte`; enviar o gold ao R2 publica o agregado.
- **Valores reais em outro ano-base:** visão `ipca_base` (`fator = fator_real(ano) ÷ fator_real(alvo)`, igual a 1 no próprio alvo); funções equivalentes em `web/src/ia_moeda.ts`.
- **Metadados:** o território vem das consultas executadas (consolidação nacional = Brasil; 27 UFs somadas = Brasil), e a fonte só cita a tabela lida de verdade (um apelido como `faixas` não vira "faixas populacionais"). Afirmações de "crescimento/queda contínuos" são conferidas contra a série anual calculada.
- **PDF:** "PDF" gera e baixa o arquivo (`web/src/pdf.ts`, sem dependências, com todas as linhas das tabelas); "Imprimir" continua abrindo a impressão do navegador.

## Pergunte aos dados: continuidade das conversas

`web/src/ia_continuidade.ts` reúne o que mantém uma análise longa de pé (testes em `web/testes/consultas.test.ts`, bloco "IA: continuidade"):

- **Consulta partida por ano.** O campo `particao` de `consultar` (`{"anos": [2011, …]}`, com o marcador `{ano}` no SQL) roda um ano por vez (uma conexão do DuckDB-WASM tem um só fluxo aberto), guarda os anos concluídos por versão dos dados e SQL, e devolve resultado **parcial** (anos que faltam e o motivo) em vez de falhar tudo. Uma nova tentativa só roda o que faltou. O estouro dos 4 minutos devolve ao modelo o pedido de dividir por ano, não de repetir a consulta ampla; o progresso aparece como "7 de 11 anos concluídos".
- **Reaproveitamento.** Resultados completos (sem erro, parciais ou truncados) da própria conversa e da mesma versão dos dados viram tabelas temporárias `res_C1…`, listadas no contexto da pergunta com objetivo, definição (`definicao` de `consultar`) e filtros; as perguntas seguintes calculam participações e variações sobre elas. Um `res_Cn` que não é da conversa é recusado.
- **Contexto longo.** Ao modelo vai um histórico compactado (`compactarParaEnvio`): as perguntas antigas perdem as tabelas (ficam em `res_Cn`) e, com muitas perguntas ou corpo grande, viram um resumo (`[RESUMO DA CONVERSA]`, até 8 mil caracteres) que preserva conclusões, recortes, consultas e ressalvas metodológicas. A conversa guardada não muda; ao reabrir uma conversa salva, os resultados guardados voltam como `res_Cn`.
- **Cancelamento.** Respostas do modelo ou consultas que chegam depois do cancelamento são descartadas e a execução antiga não escreve na tela; se o DuckDB não puder ser interrompido, a página avisa que a consulta termina em segundo plano.
- **Números.** As colunas DECIMAL da RAIS (`rais_uf`, `rais_mun`, `rais_vinculos`) e os resultados reaproveitados são DOUBLE, o que evita o estouro de DECIMAL ao multiplicar remunerações por fatores; a mensagem de overflow volta ao modelo com a correção.
- **Coerência.** A revisão da resposta recusa tema de outra cadeia na conclusão ou nos títulos (ex.: bovinos numa resposta sobre avicultura) e classe e subclasse CNAE no mesmo filtro.

Nos testes web do FNS, `FNS_CANDIDATO` pode apontar para uma pasta candidata contendo `gold/manifesto.json` e `gold/saude/fns_*.parquet`. É opcional: sem ele, vale `DATA_DIR` (e `GOLD_PUBLICADO`, quando definido), sem caminho candidato fixo.
