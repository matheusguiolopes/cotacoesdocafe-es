# Cotações ES — como colocar o site no ar

Site com o preço do café conilon tipo 7, arábica rio, pimenta-do-reino e cacau no Espírito Santo, com Londres, Dólar e Nova York. Um robô atualiza os preços sozinho a cada 30 minutos nos dias úteis. Tudo roda de graça no GitHub.

O que tem nesta pasta:

| Arquivo | Para que serve |
|---|---|
| `docs/` | O site (página, ícone e os dados de preço) |
| `coletor/coletar.py` | O robô que busca os preços e calcula as médias |
| `manual.json` | Onde você digita preços que o robô não consegue ler sozinho |
| `.github/workflows/coletar.yml` | O "despertador" que liga o robô a cada 30 minutos |

---

## Passo 1 — Criar a conta no GitHub (5 min)

1. Entre em **github.com** e clique em **Sign up**.
2. Coloque seu e-mail, crie uma senha e escolha um nome de usuário (ex.: `cotacoeses`). Esse nome vai aparecer no endereço do site.
3. Confirme o código que chega no seu e-mail.

## Passo 2 — Criar o repositório (o "lugar" do site)

1. No canto de cima, clique no **+** e depois em **New repository**.
2. Em **Repository name**, escreva `cotacoes-es`.
3. Deixe marcado **Public** (o site grátis do GitHub precisa ser público).
4. Marque **Add a README file**.
5. Clique em **Create repository**.

## Passo 3 — Enviar os arquivos

1. Descompacte o arquivo `cotacoes-es-site.zip` no seu computador.
2. No repositório, clique em **Add file → Upload files**.
3. Arraste para a janela: a pasta **docs**, a pasta **coletor** e o arquivo **manual.json**.
4. Espere terminar e clique em **Commit changes**.

## Passo 4 — Criar o "despertador" do robô

A pasta `.github` começa com ponto e às vezes fica escondida no computador. Por isso é mais fácil criar o arquivo direto no site:

1. No repositório, clique em **Add file → Create new file**.
2. No nome do arquivo, digite exatamente: `.github/workflows/coletar.yml`
3. Abra o arquivo `coletar.yml` que está na pasta descompactada (`.github/workflows/`) com o Bloco de Notas, copie tudo e cole na caixa grande.
   - Se não achar a pasta `.github`, o conteúdo também está no fim deste guia.
4. Clique em **Commit changes**.

## Passo 5 — Dar permissão para o robô salvar os preços

1. Clique em **Settings** (no topo do repositório).
2. No menu da esquerda: **Actions → General**.
3. Desça até **Workflow permissions**, marque **Read and write permissions** e clique em **Save**.

## Passo 6 — Ligar o site

1. Ainda em **Settings**, no menu da esquerda clique em **Pages**.
2. Em **Source**, escolha **Deploy from a branch**.
3. Em **Branch**, escolha **main** e, ao lado, a pasta **/docs**. Clique em **Save**.
4. Espere 1 ou 2 minutos e recarregue a página: vai aparecer o endereço do site, algo como
   **https://SEU-USUARIO.github.io/cotacoes-es/**

## Passo 7 — Rodar o robô pela primeira vez

1. Clique na aba **Actions**.
2. Se aparecer um botão verde pedindo para habilitar, clique nele.
3. Clique em **Coletar cotações** → **Run workflow** → **Run workflow**.
4. Em 1 minuto aparece um ✓ verde. Clique nele e depois em **Coletar preços** para ver quais fontes funcionaram (`[ok]`) e quais falharam (`[erro]`).

Pronto: a partir daqui ele roda sozinho a cada 30 minutos, de segunda a sexta, das 7h às 18h30.

> **Importante:** na primeira vez, me mande um print dessa tela de resultado (passo 7.4). Os sites de onde o robô tira os preços mudam de formato de vez em quando, e com o print eu ajusto o que falhar.

---

## Colocar o site na tela do celular (parece um app)

**Android (Chrome):** abra o endereço do site → toque nos 3 pontinhos ⋮ → **Adicionar à tela inicial** (ou **Instalar app**).

**iPhone (Safari):** abra o endereço → toque em **Compartilhar** (quadrado com seta) → **Adicionar à Tela de Início**.

---

## Digitar um preço na mão (Painel do Café, Cooabriel, seu comprador…)

Alguns sites só mostram o preço depois de abertos no navegador e o robô não consegue ler (Painel do Café, Painel do Produtor). Para incluir esses preços na média:

1. No repositório, clique em `manual.json` e depois no lápis ✏️ (Edit).
2. Copie uma linha existente e mude os valores. Exemplo:
   ```
   {"produto": "conilon", "nome": "Painel do Café", "obs": "Indicador conilon 7/8", "valor": 873, "data": "01/12/2026"},
   ```
   - `produto`: `conilon`, `arabica`, `pimenta` ou `cacau`
   - `valor`: café em R$ por saca; pimenta e cacau em R$ por kg (use ponto para centavos: `24.63`)
   - `data`: dd/mm/aaaa
   - Atenção às vírgulas: toda linha leva vírgula no fim, **menos a última**.
3. Clique em **Commit changes**. O robô roda sozinho em seguida e o site atualiza.

Cada preço digitado vale por 7 dias e depois sai da média sozinho.

---

## Como o preço é calculado

- **Preço ao produtor:** média simples das fontes do ES com data dos últimos 7 dias. Fontes de outro padrão (ex.: Cepea tipo 6, cacau certificado, praças da Bahia) aparecem só como referência e não entram na média.
- **Bolsas:** Londres (robusta jan/27), Nova York (arábica mar/27, cacau mar/27). Números com o atraso normal dos sites gratuitos (10 a 15 minutos).
- **"Agora ≈":** aplica ao último preço publicado a variação da bolsa e do dólar desde então. É uma estimativa.
- **Dólar:** comercial, da AwesomeAPI.
- Preços brutos, sem desconto de Funrural, frete ou classificação.

## Quando trocar o contrato da bolsa

Perto do vencimento (Londres janeiro/27, Nova York março/27), abra `coletor/coletar.py`, procure `BOLSAS` no começo do arquivo e troque o nome e o mês do contrato. Se preferir, me peça que eu te passo o trecho pronto.

## Cuidados

- O site republica preços de terceiros (Agrolink, Cooabriel, CCCV, Notícias Agrícolas, Preço do Cacau, Campo Vivo, Erasmo Agro/Painel do Produtor). Antes de divulgar amplamente ou ganhar dinheiro com ele, peça autorização a essas fontes.
- O GitHub pode pausar robôs de repositórios parados por muito tempo. Se receber um e-mail avisando, entre na aba **Actions** e reative.

---

## Conteúdo do arquivo `.github/workflows/coletar.yml`

```yaml
name: Coletar cotações

on:
  schedule:
    - cron: "*/30 10-21 * * 1-5"
  workflow_dispatch: {}
  push:
    paths:
      - "manual.json"

permissions:
  contents: write

concurrency:
  group: coletar
  cancel-in-progress: false

jobs:
  coletar:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Coletar preços
        run: python coletor/coletar.py
      - name: Salvar no site
        run: |
          git config user.name "robo-cotacoes"
          git config user.email "robo-cotacoes@users.noreply.github.com"
          git add docs/data
          if git diff --cached --quiet; then
            echo "Nada mudou."
          else
            git commit -m "Cotações atualizadas"
            git push
          fi
```
