# Rasterizador 2D com Antialiasing (TP2 — Computação Gráfica)

Aplicação de renderização 2D desenvolvida em **Python puro** para o Trabalho Prático 2 da disciplina de **Computação Gráfica** (PUC Minas). Permite construir cenas com primitivas geométricas (retas, circunferências e polígonos) em traçado preto sobre fundo branco, alternar resoluções dinamicamente e comparar a rasterização padrão com duas técnicas de suavização de bordas: **Superamostragem (SSAA)** e **Média Ponderada (Máscara 3×3)**.

Todos os algoritmos centrais de rasterização, preenchimento, antialiasing e codificação PNG (8-bit Grayscale) foram implementados manualmente sem bibliotecas gráficas externas, utilizando `tkinter` apenas para a interface gráfica.

---

## Demonstração em Vídeo

Assista à apresentação e demonstração prática da aplicação no YouTube:

[![Assistir à demonstração no YouTube](https://img.shields.io/badge/YouTube-Assistir%20Demonstra%C3%A7%C3%A3o-red?logo=youtube)](https://youtu.be/k0Tl6g2P_y8)

Link direto: https://youtu.be/k0Tl6g2P_y8

---

## Funcionalidades

* **Primitivas Geométricas 2D:**
  * Retas com **Bresenham** (aritmética inteira) e **DDA**.
  * Circunferências com **Bresenham** (simetria de 8 octantes).
  * Polígonos em contorno ou preenchidos via **Scan Line**.
* **Técnicas de Antialiasing:**
  * **Sem Antialiasing** (referência).
  * **Superamostragem (SSAA):** configurável em fator (`2x`, `3x`, `4x`, `8x`) e filtro (`Uniforme` ou `Ponderado`).
  * **Média Ponderada (3×3):** convolução espacial com a máscara `1-2-1 / 2-4-2 / 1-2-1` (dividida por 16).
* **Resolução Configurável (Janela-Visor):**
  * Cena armazenada em coordenadas normalizadas `[0, 1]`, permitindo renderizar exatamente a mesma cena em diferentes resoluções (`16` a `1600` px) ou pelos presets rápidos (`150×150`, `400×300`, `800×600` e `1200×900`).
* **Análise e Exportação:**
  * Barra inferior com tempo de renderização (ms) e estimativa de memória dos buffers em tempo real.
  * Exportação da imagem atual em PNG ou exportação comparativa em lote (3 modos × todas as resoluções preset).

---

## Como Executar

### Opção 1: Executável (Windows)
Execute diretamente o arquivo `Rasterizador2D_TP2.exe` com um clique duplo (não requer Python instalado).

### Opção 2: Código-fonte (Python 3)
Certifique-se de ter o Python 3 instalado (com `tkinter`, nativo na instalação padrão do Windows) e execute:

```bash
python rasterizador.py
```

---

## Como Utilizar

1. **Desenhar primitivas:** selecione a ferramenta na barra lateral esquerda.
   * **Bresenham Reta / DDA Reta:** clique com o botão esquerdo no ponto inicial e no ponto final.
   * **Circunferência:** clique no centro e depois em um ponto da borda para definir o raio.
   * **Polígono:** marque ou desmarque **Preencher Polígono (Scan Line)**, clique com o botão esquerdo em 3 ou mais vértices e pressione o **botão direito** para fechar a forma.
2. **Alterar resolução:** clique em um dos presets (`150×150`, `400×300`, `800×600`, `1200×900`) ou digite valores personalizados e pressione `Enter` / **Aplicar Resolução**.
3. **Comparar antialiasing:** alterne entre **Sem Antialiasing**, **Superamostragem (SSAA)** (ajustando fator e filtro) e **Média Ponderada (3×3)**; a cena é re-renderizada automaticamente com as métricas atualizadas na barra inferior.
4. **Exportar resultados:** use **Exportar PNG Atual** para salvar a visualização ativa ou **Exportar Comparação (PNGs)** para gerar automaticamente os arquivos comparativos em uma pasta.

---

## Estrutura do Repositório

```text
├── rasterizador.py                                           # Código-fonte completo
├── Rasterizador2D_TP2.exe                                    # Executável Windows
├── Computação_Gráfica___Rasterizador_2D_com_Antialising.pdf  # Documentação técnica
├── images/                                                   # Imagens PNG geradas nos testes
└── README.md                                                 # Este arquivo
```

---

## Autor

* **Samuel Horta de Faria** — Bacharelado em Ciência da Computação (PUC Minas)