# CDT Atacado System

**Online:** https://andremarrocos.github.io/CDT-Atacado-System/

Sistema simples para tirar **pedidos de atacado do Clube do Tempero Lojista**, com base no catálogo *Impacto Terracota*.

- **147 produtos** e **408 variações** (30 g / 50 g / 100 g / 250 g), com os preços exatos do catálogo.
- **52 chás** (aba Chás): 39 novos tirados de clubedotempero.com/chas com preço do site − 25% × 10 pacotes, e 13 que já estavam no catálogo.
- **12 kits** (Peixaria, Açougue, Casa de Carnes, Hortifruti, Mercearia, Minimercado, Conveniência e Posto, Autoatendimento, Casa de Temperos, Loja de Produtos Naturais, Padaria, Empório).
- **12 tipos de expositor** (balcão, gôndola 60 cm / 1 m, ponta de gôndola, centro, chão, parede, clip strip) para incluir no pedido, sem valor.
- Preços em **R$ por fardo com 10 unidades**. A quantidade do pedido é em fardos.
- Dados do cliente (todos opcionais): nome/loja, CNPJ, telefone, endereço com confirmação, forma de pagamento (Pix, Boleto, Cartão) e prazo (à vista, 7 a 35 dias e parcelados), observações.

## Como usar

1. Abra https://andremarrocos.github.io/CDT-Atacado-System/ (ou o `index.html` local, que funciona offline).
2. Use a busca, os filtros (Especiarias e Ervas, Caldos, Farinhas, Sais, Temperos, Chás) e as abas **Chás**, **Kits** e **Expositores**.
3. Toque em **+** / **−** em cada gramatura, ou digite a quantidade. A barra de baixo mostra fardos e o **valor total** em tempo real.
4. **Revisar e finalizar** → dados do cliente (opcionais), pagamento, ajuste/remova itens.
5. Escolha **Fardo** ou **Fitinha** em cada item (ou “Tudo em…”). Os dois têm 10 pacotes e o mesmo preço; PDF e separação da fábrica mostram a embalagem.
6. **Frete:** digite o valor cotado na transportadora (ex.: `89,50`). Vazio = **frete grátis**. O frete soma no total, aparece no PDF (subtotal + frete + total) e na análise.
7. **Finalizar e gerar PDF** → baixe ou **compartilhe** (WhatsApp etc. no celular). O PDF mostra a **Quantidade** (ex.: “3 fardos”, “2 kits (16 fardos)”) e os **Pacotes** de cada linha.
8. **🏭 PDF de separação (fábrica):** lista sem preços, com os kits abertos por sabor e somados, fardos/fitinhas e pacotes por sabor/gramatura e caixinha para marcar na separação.
9. **📊 Análise:** pedidos, faturamento, ticket médio, frete cobrado, fardos, faturamento por mês, produtos/kits e clientes que mais compram, formas de pagamento, lista de todos os pedidos e exportação em CSV (abre no Excel).

### Onde os pedidos ficam salvos
- **Planilha no Google Drive (toda a equipe):** cada pedido finalizado vira uma linha da aba *Pedidos* da planilha **CDT Atacado - Pedidos**, e todo mundo que abre o **link da equipe** vê os pedidos de todos os aparelhos (em *Pedidos salvos* e na *Análise*).
  - O link da equipe é o endereço do site com `#planilha=<link do script>` no final. Ele não fica no código (o repositório é público): mande só para quem pode ver os pedidos. Em *Pedidos salvos → Planilha do Google Drive → Copiar link da equipe* dá para copiar de novo.
  - Se dois celulares criarem o mesmo número no mesmo dia, a planilha dá o próximo número livre para o segundo.
  - Excluir um pedido só marca a coluna *Excluído em* na planilha (dá para recuperar apagando essa célula).
  - Sem internet, o pedido fica no celular e sobe para a planilha na próxima vez que o site abrir conectado.
- **Online (página no claude.ai):** os pedidos ficam na sua conta automaticamente.
- O pedido em andamento é salvo automaticamente no aparelho (não se perde ao fechar a página).
- **Exportar backup** / **Importar backup** geram e restauram um `.json` com os pedidos do aparelho.

### Configurar a planilha (uma vez)
1. No Google Drive, crie uma planilha chamada **CDT Atacado - Pedidos**.
2. *Extensões → Apps Script*, apague o conteúdo e cole o arquivo [`apps-script/Code.gs`](apps-script/Code.gs). Salve.
3. *Implantar → Nova implantação → App da Web*: **Executar como: Eu** e **Quem pode acessar: Qualquer pessoa**. Autorize com a sua conta.
4. Copie o link do app da Web (`https://script.google.com/macros/s/…/exec`) e monte o link da equipe:
   `https://andremarrocos.github.io/CDT-Atacado-System/#planilha=<link do app da Web>`
5. Se mudar o `Code.gs`, use *Implantar → Gerenciar implantações → Editar → Nova versão* para manter o mesmo link.

## Estrutura

```
index.html              Interface
css/style.css           Estilos (paleta terracota do catálogo)
js/catalog.js           Catálogo gerado a partir do PDF (não editar à mão)
js/order-core.js        Regras do pedido: somas em centavos, +/−, remover, totais
js/pdf.js               Geração do PDF (jsPDF + AutoTable)
js/expositores.js       Tipos de expositor (sem preço)
js/sheets-sync.js       Salvamento na planilha do Google Drive (app da Web do Apps Script)
apps-script/Code.gs     Script da planilha (lado do servidor)
js/analise.js           Análise rápida dos pedidos (cálculos + tela)
js/chas.js              Chás do site (gerado por tools/build_chas.py)
data/chas-site.json     Chás e preços lidos do site
js/app.js               Controle da tela, salvamento e histórico
data/catalog.json       Mesmo catálogo em JSON
img/produtos/           Fotos dos produtos (extraídas do catálogo)
vendor/                 jsPDF 2.5.2 e jsPDF-AutoTable 3.8.4 (sem depender de CDN)
tools/build_catalog.py  Regera o catálogo a partir de um novo PDF
tests/                  Testes unitários (Node) e ponta a ponta (Playwright)
```

## Conferência dos dados

O script de geração confere **todos os 33 preços de kit** contra a soma dos produtos que compõem cada kit — todos batem centavo a centavo, o que valida a leitura dos preços individuais. Gramaturas marcadas com “-” no catálogo não aparecem para venda. Farinha de Tapioca em Flocos e os sais (Parrilha, Açafrão, Colorau, Rosa do Himalaia) são vendidos em 250 g, como no catálogo.

## Publicar uma atualização

Antes de commitar mudanças em `js/` ou `css/`, rode `python3 tools/bump_version.py`: ele muda o `?v=` dos arquivos no `index.html` para os celulares não ficarem com a versão antiga em cache.

## Testes

```bash
npm test                       # lógica do pedido + conferência do catálogo
python3 tests/e2e_test.py      # clica na tela real, finaliza, lê o PDF e testa o salvamento
```

## Atualizar os chás

Os preços dos chás vêm do site (`data/chas-site.json`, preço por pacote em 18/11/2026). Regra: **fardo = preço do site × 0,75 × 10**. Para atualizar, troque os preços nesse arquivo e rode:

```bash
python3 tools/build_chas.py   # gera js/chas.js e mostra a comparação com o catálogo
```

As fotos dos chás novos são carregadas direto da loja (CDN da Nuvemshop); se não carregarem, aparece o logo.

## Atualizar o catálogo

```bash
mkdir -p /tmp/imgs && pdfimages -j -f 2 -l 12 NovoCatalogo.pdf /tmp/imgs/img
python3 tools/build_catalog.py NovoCatalogo.pdf
```

> Os nomes de kits/itens estão listados em `tools/build_catalog.py` e devem ser revisados se o catálogo mudar a composição dos kits.
