#Código desenvolvido por Samuel Horta de Faria - 801528
#Trabalho Prático 2 - Computação Gráfica (PUC Minas)
#Rasterizador 2D com Antialiasing (Superamostragem e Média Ponderada 3x3)

import tkinter as tk
from tkinter import messagebox, filedialog
import math
import time
import struct
import zlib
import base64
import os


#---| ESTRUTURA DE FRAMEBUFFER E CODIFICADOR PNG |---

class Framebuffer:
    """Matriz 2D em escala de cinza (0 = preto, 255 = branco)."""

    def __init__(self, width, height):
        self.width = width
        self.height = height
        #Inicia o fundo em branco (255) usando bytearray por linha para economizar memória e acelerar a escrita
        self.pixels = [bytearray([255] * width) for _ in range(height)]

    def set_pixel(self, x, y, intensity=0):
        """Define a intensidade do pixel mantendo sempre o tom mais escuro."""
        ix = int(round(x))
        iy = int(round(y))
        if 0 <= ix < self.width and 0 <= iy < self.height:
            #Garante que o valor fique limitado ao intervalo válido de 8 bits [0, 255]
            val = 0 if intensity < 0 else (255 if intensity > 255 else int(round(intensity)))
            #Só sobrescreve se o novo tom for mais escuro (evita que sobreposições apaguem traços já desenhados)
            if val < self.pixels[iy][ix]:
                self.pixels[iy][ix] = val

    def set_pixel_with_brush(self, x, y, brush_offsets, intensity=0):
        """Pinta uma região ao redor de (x, y) para manter a espessura proporcional na superamostragem."""
        ix = int(round(x))
        iy = int(round(y))
        val = 0 if intensity < 0 else (255 if intensity > 255 else int(round(intensity)))
        w = self.width
        h = self.height
        pixels = self.pixels
        #Aplica todos os deslocamentos do pincel respeitando os limites do buffer
        for dx, dy in brush_offsets:
            px = ix + dx
            py = iy + dy
            if 0 <= px < w and 0 <= py < h:
                if val < pixels[py][px]:
                    pixels[py][px] = val


def encode_png_grayscale(width, height, rows, compress_level=6):
    """Codifica a matriz de tons de cinza diretamente no formato PNG (sem usar bibliotecas externas de imagem)."""
    def make_chunk(chunk_type, data):
        #Todo bloco (chunk) PNG segue o padrão: tamanho (4B) + tipo (4B) + dados + checksum CRC32 (4B)
        length = struct.pack(">I", len(data))
        crc = struct.pack(">I", zlib.crc32(chunk_type + data) & 0xFFFFFFFF)
        return length + chunk_type + data + crc

    #Assinatura fixa que identifica o arquivo como PNG
    signature = b"\x89PNG\r\n\x1a\n"
    #Cabeçalho IHDR: largura, altura, 8 bits/pixel, tipo 0 (escala de cinza), compressão/filtro/interlace padrão
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    ihdr = make_chunk(b"IHDR", ihdr_data)

    #Prepara os dados da imagem: cada linha precisa iniciar com o byte de filtro 0 (sem filtro PNG)
    raw_data = b"".join(b"\x00" + bytes(row) for row in rows)
    idat = make_chunk(b"IDAT", zlib.compress(raw_data, level=compress_level))
    #Bloco final obrigatório que encerra o arquivo PNG
    iend = make_chunk(b"IEND", b"")
    return signature + ihdr + idat + iend


def save_framebuffer_png(fb, filepath):
    """Gera os bytes PNG do framebuffer e grava o arquivo no disco."""
    png_bytes = encode_png_grayscale(fb.width, fb.height, fb.pixels, compress_level=6)
    with open(filepath, "wb") as f:
        f.write(png_bytes)


#---| MOTOR DE RASTERIZAÇÃO 2D E TÉCNICAS DE ANTIALIASING |---

class Rasterizer2D:
    """Implementação própria de rasterização de primitivas, preenchimento e antialiasing."""

    #----| Auxiliares Geométricos |----

    @staticmethod
    def make_brush_offsets(thickness):
        """Gera deslocamentos circulares de diâmetro 'thickness' para traços na superamostragem."""
        if thickness <= 1:
            return [(0, 0)]
        #Centraliza a grade de deslocamentos e mantém apenas os pontos dentro do círculo de raio thickness/2
        start = -(thickness // 2)
        end = start + thickness - 1
        center = (start + end) / 2.0
        r2 = (thickness / 2.0) ** 2 + 1e-6  #Pequena tolerância numérica para evitar perda por ponto flutuante
        offsets = []
        for dy in range(start, end + 1):
            for dx in range(start, end + 1):
                if (dx - center) ** 2 + (dy - center) ** 2 <= r2:
                    offsets.append((dx, dy))
        return offsets

    #----| Conversão Janela-Visor (Coordenadas Normalizadas -> Coordenadas do Buffer) |----

    @staticmethod
    def map_point(pt_norm, width, height):
        #Converte coordenadas normalizadas [0, 1] para a resolução real do buffer (permite trocar resolução sem perder a cena)
        return (pt_norm[0] * (width - 1), pt_norm[1] * (height - 1))

    @staticmethod
    def map_radius(r_norm, width, height):
        #Usa o menor lado como referência para que a circunferência não distorça em elipse em telas não quadradas
        return r_norm * (min(width, height) - 1)

    #----| Primitivas Básicas (Sem Antialiasing) |----

    @classmethod
    def dda_line(cls, fb, x1, y1, x2, y2, brush_offsets):
        """Rasterização de reta via algoritmo DDA (incrementos fracionários uniformes)."""
        x1, y1 = int(round(x1)), int(round(y1))
        x2, y2 = int(round(x2)), int(round(y2))
        dx = x2 - x1
        dy = y2 - y1
        #A quantidade de passos é definida pelo eixo de maior variação para evitar falhas no traço
        passos = abs(dx) if abs(dx) > abs(dy) else abs(dy)

        if passos == 0:
            fb.set_pixel_with_brush(x1, y1, brush_offsets, 0)
            return

        x_incr = dx / passos
        y_incr = dy / passos
        x, y = float(x1), float(y1)
        fb.set_pixel_with_brush(x, y, brush_offsets, 0)

        for _ in range(int(passos)):
            x += x_incr
            y += y_incr
            fb.set_pixel_with_brush(x, y, brush_offsets, 0)

    @classmethod
    def bresenham_line(cls, fb, x1, y1, x2, y2, brush_offsets):
        """Rasterização de reta via Bresenham genérico usando apenas aritmética inteira."""
        x1, y1 = int(round(x1)), int(round(y1))
        x2, y2 = int(round(x2)), int(round(y2))
        dx = abs(x2 - x1)
        dy = abs(y2 - y1)
        #Define a direção do avanço em cada eixo (cobre todos os 8 octantes)
        incrx = 1 if x2 >= x1 else -1
        incry = 1 if y2 >= y1 else -1
        x, y = x1, y1
        fb.set_pixel_with_brush(x, y, brush_offsets, 0)

        #Caso 1: inclinação suave (|m| < 1) -> avança sempre em X e decide se incrementa Y pelo erro acumulado p
        if dy < dx:
            p = 2 * dy - dx
            const1 = 2 * dy
            const2 = 2 * (dy - dx)
            for _ in range(dx):
                x += incrx
                if p < 0:
                    p += const1
                else:
                    y += incry
                    p += const2
                fb.set_pixel_with_brush(x, y, brush_offsets, 0)
        #Caso 2: inclinação acentuada (|m| >= 1) -> avança sempre em Y e decide se incrementa X
        else:
            p = 2 * dx - dy
            const1 = 2 * dx
            const2 = 2 * (dx - dy)
            for _ in range(dy):
                y += incry
                if p < 0:
                    p += const1
                else:
                    x += incrx
                    p += const2
                fb.set_pixel_with_brush(x, y, brush_offsets, 0)

    @classmethod
    def bresenham_circle(cls, fb, xc, yc, r, brush_offsets):
        """Rasterização de circunferência via Bresenham calculando 1 octante e espelhando nos outros 7."""
        xc, yc, r = int(round(xc)), int(round(yc)), int(round(r))
        if r <= 0:
            fb.set_pixel_with_brush(xc, yc, brush_offsets, 0)
            return

        #Inicia no topo do círculo (0, r) e percorre até a diagonal x == y (45 graus)
        x = 0
        y = r
        p = 3 - 2 * r  #Variável de decisão inicial inteira
        cls._plot_circle_points(fb, xc, yc, x, y, brush_offsets)

        while x < y:
            if p < 0:
                #Ponto mais próximo está à direita (E): mantém y
                p = p + 4 * x + 6
            else:
                #Ponto mais próximo está abaixo e à direita (SE): decrementa y
                p = p + 4 * (x - y) + 10
                y -= 1
            x += 1
            cls._plot_circle_points(fb, xc, yc, x, y, brush_offsets)

    @staticmethod
    def _plot_circle_points(fb, xc, yc, x, y, brush_offsets):
        #Aproveita a simetria da circunferência para pintar os 8 octantes de uma só vez
        pontos = (
            (xc + x, yc + y), (xc - x, yc + y), (xc + x, yc - y), (xc - x, yc - y),
            (xc + y, yc + x), (xc - y, yc + x), (xc + y, yc - x), (xc - y, yc - x),
        )
        for px, py in pontos:
            fb.set_pixel_with_brush(px, py, brush_offsets, 0)

    @staticmethod
    def scanline_fill(fb, vertices, intensity=0):
        """Preenchimento de polígonos por varredura horizontal (Scan Line)."""
        if len(vertices) < 3:
            return

        #Limita a varredura vertical apenas à faixa ocupada pelo polígono
        ys = [v[1] for v in vertices]
        ymin = max(0, int(math.floor(min(ys))))
        ymax = min(fb.height - 1, int(math.ceil(max(ys))))
        n = len(vertices)

        for y in range(ymin, ymax + 1):
            intersections = []
            #Calcula a interseção da linha de varredura y com cada aresta do polígono
            for i in range(n):
                x1, y1 = vertices[i]
                x2, y2 = vertices[(i + 1) % n]
                if y1 == y2:
                    continue  #Ignora arestas horizontais
                #Intervalo semiaberto [y_min, y_max) evita contagem dupla nos vértices compartilhados
                if (y1 <= y < y2) or (y2 <= y < y1):
                    x_int = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
                    intersections.append(x_int)

            #Ordena em X e preenche os intervalos entre pares consecutivos (regra de paridade par/ímpar)
            intersections.sort()
            for i in range(0, len(intersections) - 1, 2):
                x_start = max(0, int(math.ceil(intersections[i])))
                x_end = min(fb.width - 1, int(math.floor(intersections[i + 1])))
                for x in range(x_start, x_end + 1):
                    fb.set_pixel(x, y, intensity)

    #----| Renderização da Cena nos Diferentes Modos |----

    @classmethod
    def _rasterize_scene_discrete(cls, fb, scene, stroke_thickness=1):
        """Percorre todas as primitivas da cena e as rasteriza no framebuffer alvo."""
        w, h = fb.width, fb.height
        brush = cls.make_brush_offsets(stroke_thickness)

        for obj in scene:
            obj_type = obj["type"]
            if obj_type == "line":
                p1 = cls.map_point(obj["pts"][0], w, h)
                p2 = cls.map_point(obj["pts"][1], w, h)
                if obj.get("algo") == "DDA":
                    cls.dda_line(fb, p1[0], p1[1], p2[0], p2[1], brush)
                else:
                    cls.bresenham_line(fb, p1[0], p1[1], p2[0], p2[1], brush)

            elif obj_type == "circle":
                xc, yc = cls.map_point(obj["center"], w, h)
                r = cls.map_radius(obj["r_norm"], w, h)
                cls.bresenham_circle(fb, xc, yc, r, brush)

            elif obj_type == "polygon":
                verts = [cls.map_point(p, w, h) for p in obj["pts"]]
                if obj.get("filled", False):
                    cls.scanline_fill(fb, verts, intensity=0)
                else:
                    #Polígono sem preenchimento: conecta cada vértice ao próximo formando um contorno fechado
                    n = len(verts)
                    for i in range(n):
                        p1 = verts[i]
                        p2 = verts[(i + 1) % n]
                        cls.bresenham_line(fb, p1[0], p1[1], p2[0], p2[1], brush)

    @classmethod
    def render_no_aa(cls, scene, width, height):
        """Modo 1: Rasterização direta na resolução final sem suavização."""
        fb = Framebuffer(width, height)
        cls._rasterize_scene_discrete(fb, scene, stroke_thickness=1)
        return fb

    @classmethod
    def render_supersampling(cls, scene, width, height, factor=4, ssaa_filter="Uniforme"):
        """Modo 2: Antialiasing por Superamostragem (renderiza em grade N vezes maior e reduz)."""
        hi_w = width * factor
        hi_h = height * factor
        hi_fb = Framebuffer(hi_w, hi_h)

        #1. Rasteriza em alta resolução; o traço usa espessura 'factor' para não ficar fino/claro demais após a média
        cls._rasterize_scene_discrete(hi_fb, scene, stroke_thickness=factor)

        #2. Downsampling: combina cada bloco (factor x factor) de subpixels em 1 pixel final
        out_fb = Framebuffer(width, height)
        hi_pixels = hi_fb.pixels
        out_pixels = out_fb.pixels

        if ssaa_filter == "Uniforme":
            #Média aritmética simples (todos os subpixels do bloco têm o mesmo peso)
            total_sub = factor * factor
            half_total = total_sub // 2  #Somado antes da divisão inteira para arredondar ao inteiro mais próximo
            for y in range(height):
                rows_slice = hi_pixels[y * factor : (y + 1) * factor]
                out_row = out_pixels[y]
                for x in range(width):
                    bx = x * factor
                    bx_end = bx + factor
                    soma = 0
                    for r in rows_slice:
                        soma += sum(r[bx:bx_end])
                    out_row[x] = (soma + half_total) // total_sub
        else:
            #Filtro Ponderado: gera pesos triangulares maiores no centro do bloco
            #(para factor=3 resulta exatamente na máscara 1-2-1 / 2-4-2 / 1-2-1)
            w1d = [min(i + 1, factor - i) for i in range(factor)]
            weights_2d = [[wy * wx for wx in w1d] for wy in w1d]
            total_weight = sum(sum(row) for row in weights_2d)
            half_w = total_weight // 2

            for y in range(height):
                base_y = y * factor
                out_row = out_pixels[y]
                for x in range(width):
                    base_x = x * factor
                    soma = 0
                    for sy in range(factor):
                        src_row = hi_pixels[base_y + sy]
                        w_row = weights_2d[sy]
                        for sx in range(factor):
                            soma += src_row[base_x + sx] * w_row[sx]
                    out_row[x] = (soma + half_w) // total_weight

        return out_fb

    @classmethod
    def render_weighted_mask_3x3(cls, scene, width, height):
        """Modo 3: Suavização por Média Ponderada aplicando convolução 3x3 sobre a imagem rasterizada."""
        #Gera primeiro a imagem discreta na resolução final para então aplicar o filtro espacial
        src_fb = cls.render_no_aa(scene, width, height)
        out_fb = Framebuffer(width, height)
        src = src_fb.pixels
        out = out_fb.pixels

        #Máscara de pesos (soma total = 16 no interior da imagem), dando maior peso ao pixel central
        kernel = (
            (1, 2, 1),
            (2, 4, 2),
            (1, 2, 1),
        )

        for y in range(height):
            out_row = out[y]
            for x in range(width):
                soma = 0
                peso_total = 0
                #Percorre a vizinhança 3x3; acumula apenas vizinhos dentro da imagem para não escurecer as bordas
                for ky in (-1, 0, 1):
                    ny = y + ky
                    if 0 <= ny < height:
                        srow = src[ny]
                        krow = kernel[ky + 1]
                        for kx in (-1, 0, 1):
                            nx = x + kx
                            if 0 <= nx < width:
                                peso = krow[kx + 1]
                                soma += srow[nx] * peso
                                peso_total += peso
                out_row[x] = (soma + peso_total // 2) // peso_total
        return out_fb


#---| INTERFACE GRÁFICA TKINTER (BASEADA NO TP1) |---

class CGApp:
    #--------| INICIALIZAÇÃO |--------
    def __init__(self, root):
        self.root = root
        self.root.title("TP2 CG - Rasterizador 2D com Antialiasing")
        self.root.configure(bg="#E0FFFF")

        #Dimensões fixas da área de visualização (canvas) na janela
        self.canvas_width = 800
        self.canvas_height = 600

        #Presets de resolução usados nos botões rápidos e na exportação comparativa
        self.resolution_presets = [
            (150, 150),
            (400, 300),
            (800, 600),
            (1200, 900),
        ]

        #Barra de Ferramentas lateral (pack_propagate impede que os botões alterem sua largura)
        self.tools_frame = tk.Frame(root, width=250, bg="#E0FFFF", padx=12, pady=10)
        self.tools_frame.pack(side=tk.LEFT, fill=tk.Y)
        self.tools_frame.pack_propagate(False)

        #Área direita contendo o Canvas, a barra de custo computacional e a dica de uso
        right_frame = tk.Frame(root, bg="#E0FFFF")
        right_frame.pack(side=tk.RIGHT, expand=True, fill=tk.BOTH, padx=(0, 12), pady=10)

        self.canvas = tk.Canvas(
            right_frame,
            width=self.canvas_width,
            height=self.canvas_height,
            bg="#D6EAF8",
            highlightthickness=1,
            highlightbackground="#CCCCCC",
        )
        self.canvas.pack(expand=True, fill=tk.BOTH)

        #Barra inferior que exibe modo ativo, uso estimado de memória do buffer e tempo de renderização
        self.status_label = tk.Label(
            right_frame,
            text="",
            bg="#FFFFFF",
            fg="#1B4F72",
            font=("Consolas", 9, "bold"),
            anchor="w",
            padx=8,
            pady=5,
            relief="solid",
            borderwidth=1,
        )
        self.status_label.pack(fill=tk.X, pady=(6, 2))

        self.tip_label = tk.Label(
            right_frame,
            text="Dica: Clique esquerdo marca pontos. Para Polígono, clique direito fecha a forma.",
            bg="#E0FFFF",
            fg="#2C3E50",
            font=("Segoe UI", 9),
            anchor="w",
        )
        self.tip_label.pack(fill=tk.X)

        #Estruturas de estado da cena e da visualização
        self.current_tool = "Bresenham Reta"
        self.clicks = []            #Cliques em andamento (em coordenadas normalizadas 0..1)
        self.scene = []             #Lista de primitivas desenhadas (independentes da resolução)
        self.buttons = {}
        self.current_fb = None      #Último framebuffer renderizado (usado na exportação PNG)
        self.tk_img = None          #Referência mantida no objeto para evitar coleta de lixo do Tkinter
        self.view_rect = (0, 0, self.canvas_width, self.canvas_height)  #Posição/tamanho real da imagem no canvas

        #Variáveis reativas dos controles da barra lateral
        self.fill_polygon_var = tk.BooleanVar(value=True)
        self.width_var = tk.StringVar(value="400")
        self.height_var = tk.StringVar(value="300")
        self.aa_mode_var = tk.StringVar(value="none")
        self.ssaa_factor_var = tk.IntVar(value=4)
        self.ssaa_filter_var = tk.StringVar(value="Uniforme")

        #Monta os controles da barra lateral
        self.setup_sidebar()

        #Vincula os cliques do mouse no canvas (esquerdo = marca ponto, direito = fecha polígono)
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Button-3>", self.on_right_click)

        #Renderização inicial da folha em branco
        self.render_and_display()

    #----| Constrói a barra lateral |----
    def setup_sidebar(self):
        #1. Seleção de Primitivas
        tk.Label(
            self.tools_frame, text="Primitivas 2D",
            bg="#E0FFFF", fg="#2C3E50", font=("Segoe UI", 11, "bold")
        ).pack(anchor="w", pady=(0, 4))

        tools = ["Bresenham Reta", "DDA Reta", "Circunferência", "Polígono"]
        for tool in tools:
            btn = tk.Button(
                self.tools_frame, text=tool,
                command=lambda t=tool: self.select_tool(t),
                bg="#FFFFFF", fg="#34495E", font=("Segoe UI", 9, "bold"),
                relief="flat", borderwidth=0, activebackground="#B0E0E6",
                pady=4, cursor="hand2"
            )
            btn.pack(fill=tk.X, pady=2)
            self.buttons[tool] = btn

        tk.Checkbutton(
            self.tools_frame, text="Preencher Polígono (Scan Line)",
            variable=self.fill_polygon_var,
            bg="#E0FFFF", fg="#2C3E50", activebackground="#E0FFFF",
            font=("Segoe UI", 8, "bold"), cursor="hand2"
        ).pack(anchor="w", pady=(2, 6))

        tk.Button(
            self.tools_frame, text="Limpar Tela", command=self.clear_screen,
            bg="#FFEBEE", fg="#C0392B", font=("Segoe UI", 9, "bold"),
            relief="flat", pady=5, cursor="hand2"
        ).pack(fill=tk.X, pady=(0, 10))

        #2. Configuração de Resolução (entrada manual + presets rápidos)
        tk.Label(
            self.tools_frame, text="Resolução (Largura × Altura)",
            bg="#E0FFFF", fg="#2C3E50", font=("Segoe UI", 10, "bold")
        ).pack(anchor="w", pady=(2, 2))

        res_row = tk.Frame(self.tools_frame, bg="#E0FFFF")
        res_row.pack(fill=tk.X, pady=(0, 3))

        #Pressionar Enter nos campos já aplica a nova resolução imediatamente
        entry_w = tk.Entry(res_row, textvariable=self.width_var, width=7, justify="center")
        entry_w.pack(side=tk.LEFT, expand=True, fill=tk.X)
        entry_w.bind("<Return>", lambda _e: self.render_and_display())

        tk.Label(res_row, text=" × ", bg="#E0FFFF", fg="#2C3E50", font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)

        entry_h = tk.Entry(res_row, textvariable=self.height_var, width=7, justify="center")
        entry_h.pack(side=tk.LEFT, expand=True, fill=tk.X)
        entry_h.bind("<Return>", lambda _e: self.render_and_display())

        tk.Button(
            self.tools_frame, text="Aplicar Resolução",
            command=self.render_and_display,
            bg="#3498DB", fg="#FFFFFF", font=("Segoe UI", 8, "bold"),
            relief="flat", pady=3, cursor="hand2"
        ).pack(fill=tk.X, pady=(0, 4))

        #Organiza os 4 presets em grade 2x2 para melhor aproveitamento do espaço lateral
        preset_frame = tk.Frame(self.tools_frame, bg="#E0FFFF")
        preset_frame.pack(fill=tk.X, pady=(0, 10))
        preset_frame.columnconfigure(0, weight=1)
        preset_frame.columnconfigure(1, weight=1)

        for idx, (pw, ph) in enumerate(self.resolution_presets):
            tk.Button(
                preset_frame, text=f"{pw}×{ph}",
                command=lambda w=pw, h=ph: self.set_resolution_preset(w, h),
                bg="#FFFFFF", fg="#34495E", font=("Segoe UI", 8),
                relief="flat", pady=2, cursor="hand2"
            ).grid(row=idx // 2, column=idx % 2, sticky="ew", padx=1, pady=1)

        #3. Escolha da Técnica de Antialiasing (re-renderiza automaticamente ao alternar)
        tk.Label(
            self.tools_frame, text="Técnica de Antialiasing",
            bg="#E0FFFF", fg="#2C3E50", font=("Segoe UI", 10, "bold")
        ).pack(anchor="w", pady=(2, 2))

        modes = [
            ("Sem Antialiasing", "none"),
            ("Superamostragem (SSAA)", "ssaa"),
            ("Média Ponderada (3×3)", "weighted"),
        ]
        for text, val in modes:
            tk.Radiobutton(
                self.tools_frame, text=text, variable=self.aa_mode_var, value=val,
                command=self.render_and_display,
                bg="#E0FFFF", fg="#2C3E50", activebackground="#E0FFFF",
                font=("Segoe UI", 9), anchor="w", cursor="hand2"
            ).pack(fill=tk.X)

        #4. Parâmetros específicos da Superamostragem (fator de multiplicação da grade e tipo de filtro)
        tk.Label(
            self.tools_frame, text="Parâmetros SSAA",
            bg="#E0FFFF", fg="#2C3E50", font=("Segoe UI", 9, "bold")
        ).pack(anchor="w", pady=(8, 2))

        factor_row = tk.Frame(self.tools_frame, bg="#E0FFFF")
        factor_row.pack(fill=tk.X)
        tk.Label(factor_row, text="Fator:", bg="#E0FFFF", fg="#2C3E50", font=("Segoe UI", 8)).pack(side=tk.LEFT)
        for f in (2, 3, 4, 8):
            tk.Radiobutton(
                factor_row, text=f"{f}x", variable=self.ssaa_factor_var, value=f,
                command=self._on_ssaa_param_change,
                bg="#E0FFFF", fg="#2C3E50", activebackground="#E0FFFF",
                font=("Segoe UI", 8), cursor="hand2"
            ).pack(side=tk.LEFT, padx=1)

        filter_row = tk.Frame(self.tools_frame, bg="#E0FFFF")
        filter_row.pack(fill=tk.X, pady=(0, 10))
        tk.Label(filter_row, text="Filtro:", bg="#E0FFFF", fg="#2C3E50", font=("Segoe UI", 8)).pack(side=tk.LEFT)
        for flt in ("Uniforme", "Ponderado"):
            tk.Radiobutton(
                filter_row, text=flt, variable=self.ssaa_filter_var, value=flt,
                command=self._on_ssaa_param_change,
                bg="#E0FFFF", fg="#2C3E50", activebackground="#E0FFFF",
                font=("Segoe UI", 8), cursor="hand2"
            ).pack(side=tk.LEFT, padx=2)

        #5. Exportação em PNG (imagem individual ou lote comparativo)
        tk.Label(
            self.tools_frame, text="Exportação",
            bg="#E0FFFF", fg="#2C3E50", font=("Segoe UI", 10, "bold")
        ).pack(anchor="w", pady=(2, 4))

        tk.Button(
            self.tools_frame, text="Exportar PNG Atual",
            command=self.export_current_png,
            bg="#2E86C1", fg="#FFFFFF", font=("Segoe UI", 9, "bold"),
            relief="flat", pady=5, cursor="hand2"
        ).pack(fill=tk.X, pady=2)

        tk.Button(
            self.tools_frame, text="Exportar Comparação (PNGs)",
            command=self.export_comparison_pngs,
            bg="#1B4F72", fg="#FFFFFF", font=("Segoe UI", 9, "bold"),
            relief="flat", pady=5, cursor="hand2"
        ).pack(fill=tk.X, pady=2)

        self.select_tool("Bresenham Reta")

    #----| Seleção de Ferramentas e Presets |----
    def select_tool(self, tool):
        """Ativa a ferramenta escolhida, descarta cliques pendentes e destaca o botão ativo."""
        self.current_tool = tool
        self.clicks = []
        self.canvas.delete("temp_click")

        for name, btn in self.buttons.items():
            btn.config(bg="#FFFFFF", fg="#34495E")
        if tool in self.buttons:
            self.buttons[tool].config(bg="#3498DB", fg="#FFFFFF")

    def set_resolution_preset(self, w, h):
        """Preenche os campos de resolução com o preset clicado e re-renderiza a cena."""
        self.width_var.set(str(w))
        self.height_var.set(str(h))
        self.render_and_display()

    def _on_ssaa_param_change(self):
        #Só re-renderiza ao mudar fator/filtro se o modo SSAA estiver selecionado no momento
        if self.aa_mode_var.get() == "ssaa":
            self.render_and_display()

    def _parse_resolution(self):
        """Valida se largura e altura são inteiros dentro do limite seguro (16 a 1600 px)."""
        try:
            w = int(self.width_var.get())
            h = int(self.height_var.get())
            if w < 16 or h < 16 or w > 1600 or h > 1600:
                raise ValueError
            return w, h
        except ValueError:
            messagebox.showerror("Resolução inválida", "Informe inteiros entre 16 e 1600 para largura e altura.")
            return None

    #----| Eventos de Mouse (Conversão Canvas -> Coordenadas Normalizadas) |----
    def _canvas_to_normalized(self, x, y):
        """Mapeia um clique no canvas para coordenadas normalizadas [0, 1] dentro da área útil da imagem."""
        ox, oy, disp_w, disp_h = self.view_rect
        if not (ox <= x <= ox + disp_w and oy <= y <= oy + disp_h):
            return None  #Ignora cliques fora da área da imagem (margens cinza/azuladas)
        nx = (x - ox) / max(1, disp_w - 1)
        ny = (y - oy) / max(1, disp_h - 1)
        return (nx, ny)

    def on_click(self, event):
        """Registra pontos com o botão esquerdo e finaliza primitivas de 2 cliques (retas e círculos)."""
        norm = self._canvas_to_normalized(event.x, event.y)
        if norm is None:
            return

        self.clicks.append(norm)
        #Marca visual temporária indicando onde o usuário clicou
        self.canvas.create_oval(event.x - 3, event.y - 3, event.x + 3, event.y + 3, fill="red", outline="red", tags="temp_click")

        if self.current_tool in ("Bresenham Reta", "DDA Reta"):
            if len(self.clicks) == 2:
                algo = "DDA" if self.current_tool == "DDA Reta" else "Bresenham"
                self.scene.append({"type": "line", "algo": algo, "pts": self.clicks.copy()})
                self.clicks = []
                self.render_and_display()

        elif self.current_tool == "Circunferência":
            if len(self.clicks) == 2:
                #Calcula o raio em pixels exibidos e normaliza pelo menor lado para manter a proporção circular
                ox, oy, disp_w, disp_h = self.view_rect
                p0 = (self.clicks[0][0] * disp_w, self.clicks[0][1] * disp_h)
                p1 = (self.clicks[1][0] * disp_w, self.clicks[1][1] * disp_h)
                r_norm = math.hypot(p1[0] - p0[0], p1[1] - p0[1]) / min(disp_w, disp_h)
                self.scene.append({"type": "circle", "center": self.clicks[0], "r_norm": r_norm})
                self.clicks = []
                self.render_and_display()

    def on_right_click(self, event):
        """Finaliza o polígono conectando os vértices marcados com o botão esquerdo."""
        if self.current_tool == "Polígono" and len(self.clicks) >= 3:
            self.scene.append({
                "type": "polygon",
                "pts": self.clicks.copy(),
                "filled": self.fill_polygon_var.get(),
            })
            self.clicks = []
            self.render_and_display()
        elif self.current_tool == "Polígono" and len(self.clicks) > 0:
            messagebox.showinfo("Polígono", "Marque pelo menos 3 vértices com o botão esquerdo antes de fechar.")

    def clear_screen(self):
        """Remove todas as primitivas da cena e limpa a área de desenho."""
        self.scene = []
        self.clicks = []
        self.render_and_display()

    #----| Renderização e Exibição |----
    def _render_mode(self, mode, w, h):
        """Executa o algoritmo escolhido, mede o tempo (ms) e calcula o custo de memória dos buffers."""
        t0 = time.perf_counter()
        if mode == "none":
            fb = Rasterizer2D.render_no_aa(self.scene, w, h)
            buf_desc = f"{w}×{h}"
            mem_kb = (w * h) / 1024.0
        elif mode == "ssaa":
            f = self.ssaa_factor_var.get()
            fb = Rasterizer2D.render_supersampling(
                self.scene, w, h,
                factor=f,
                ssaa_filter=self.ssaa_filter_var.get(),
            )
            buf_desc = f"{w * f}×{h * f}"
            #Contabiliza o buffer de alta resolução (N*W x N*H) somado ao buffer final (W x H)
            mem_kb = ((w * f) * (h * f) + (w * h)) / 1024.0
        else:
            fb = Rasterizer2D.render_weighted_mask_3x3(self.scene, w, h)
            buf_desc = f"2×({w}×{h})"
            #Contabiliza o buffer de entrada e o buffer filtrado de saída
            mem_kb = (2 * w * h) / 1024.0

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return fb, elapsed_ms, buf_desc, mem_kb

    def _build_preview_image(self, fb):
        """Adapta o framebuffer ao tamanho do canvas para exibição sem distorcer os resultados do antialiasing."""
        cw = self.canvas_width
        ch = self.canvas_height
        #Calcula escala uniforme para caber no canvas mantendo a proporção da resolução escolhida
        scale = min(cw / fb.width, ch / fb.height)
        disp_w = max(1, int(round(fb.width * scale)))
        disp_h = max(1, int(round(fb.height * scale)))
        ox = (cw - disp_w) // 2
        oy = (ch - disp_h) // 2
        self.view_rect = (ox, oy, disp_w, disp_h)

        if disp_w == fb.width and disp_h == fb.height:
            #Escala exata 1:1 (ex.: 800x600) -> exibe os pixels originais diretamente
            display_rows = fb.pixels

        elif disp_w >= fb.width and disp_h >= fb.height:
            #Ampliação (baixas resoluções): Nearest Neighbor preserva cada pixel real sem borramento artificial
            x_map = [min(fb.width - 1, int(x * fb.width / disp_w)) for x in range(disp_w)]
            row_cache = {}  #Evita recomputar linhas repetidas na ampliação vertical
            display_rows = []
            for y in range(disp_h):
                sy = min(fb.height - 1, int(y * fb.height / disp_h))
                if sy not in row_cache:
                    src_row = fb.pixels[sy]
                    row_cache[sy] = bytes(src_row[sx] for sx in x_map)
                display_rows.append(row_cache[sy])

        else:
            #Redução (resoluções maiores que o canvas, ex.: 1200x900):
            #pega o pixel mais escuro (mínimo) de cada bloco para impedir falhas em traços finos de 1px na prévia
            x_ranges = []
            for x in range(disp_w):
                sx0 = (x * fb.width) // disp_w
                sx1 = ((x + 1) * fb.width) // disp_w
                if sx1 <= sx0:
                    sx1 = sx0 + 1
                x_ranges.append((sx0, sx1))

            display_rows = []
            for y in range(disp_h):
                sy0 = (y * fb.height) // disp_h
                sy1 = ((y + 1) * fb.height) // disp_h
                if sy1 <= sy0:
                    sy1 = sy0 + 1

                #Combina verticalmente as linhas do bloco mantendo sempre o menor valor (mais escuro)
                merged = fb.pixels[sy0]
                for sy in range(sy0 + 1, sy1):
                    merged = bytes(map(min, merged, fb.pixels[sy]))

                #Combina horizontalmente cada faixa de colunas do bloco
                display_rows.append(bytes(
                    merged[sx0] if sx1 - sx0 == 1 else min(merged[sx0:sx1])
                    for sx0, sx1 in x_ranges
                ))

        #Converte a prévia em PNG em memória (compressão rápida nível 1) para exibir no tk.PhotoImage
        png_bytes = encode_png_grayscale(disp_w, disp_h, display_rows, compress_level=1)
        b64_data = base64.b64encode(png_bytes).decode("ascii")
        return tk.PhotoImage(data=b64_data, format="png"), ox, oy, disp_w, disp_h

    def render_and_display(self):
        """Re-renderiza a cena atual no modo selecionado, atualiza o canvas e exibe o custo computacional."""
        res = self._parse_resolution()
        if res is None:
            return
        w, h = res
        mode = self.aa_mode_var.get()

        #Altera o cursor para indicar processamento (útil em resoluções altas com SSAA 8x)
        self.root.config(cursor="watch")
        self.root.update_idletasks()
        try:
            fb, elapsed_ms, buf_desc, mem_kb = self._render_mode(mode, w, h)
            self.current_fb = fb
            self.tk_img, ox, oy, disp_w, disp_h = self._build_preview_image(fb)
        finally:
            self.root.config(cursor="")

        #Desenha a imagem centralizada e uma moldura fina delimitando a área útil
        self.canvas.delete("all")
        self.canvas.create_image(ox, oy, anchor="nw", image=self.tk_img)
        self.canvas.create_rectangle(ox, oy, ox + disp_w, oy + disp_h, outline="#5D6D7E", width=1)

        mode_names = {
            "none": "Sem Antialiasing",
            "ssaa": f"SSAA {self.ssaa_factor_var.get()}x ({self.ssaa_filter_var.get()})",
            "weighted": "Média Ponderada 3×3",
        }
        self.status_label.config(
            text=(
                f"Modo: {mode_names[mode]}  |  "
                f"Buffer: {buf_desc} (~{mem_kb:.1f} KB)  |  "
                f"Tempo: {elapsed_ms:.2f} ms"
            )
        )

    #----| Exportação em PNG |----
    def export_current_png(self):
        """Salva apenas a imagem atualmente exibida em sua resolução real (W x H)."""
        if self.current_fb is None:
            return
        filepath = filedialog.asksaveasfilename(
            title="Exportar imagem renderizada",
            defaultextension=".png",
            filetypes=[("Imagem PNG", "*.png")],
        )
        if not filepath:
            return
        try:
            save_framebuffer_png(self.current_fb, filepath)
            messagebox.showinfo("Sucesso", f"Imagem exportada com sucesso:\n{filepath}")
        except OSError as exc:
            messagebox.showerror("Erro ao salvar", str(exc))

    def export_comparison_pngs(self):
        """Renderiza e salva a mesma cena nos 3 modos para todos os presets (mais resolução custom, se houver)."""
        res = self._parse_resolution()
        if res is None:
            return
        if not self.scene:
            messagebox.showwarning("Cena vazia", "Desenhe pelo menos uma primitiva antes de exportar a comparação.")
            return

        folder = filedialog.askdirectory(title="Escolha a pasta para salvar as imagens comparativas")
        if not folder:
            return

        #Inclui todos os presets padrão e adiciona a resolução digitada caso seja diferente deles
        resolutions = list(self.resolution_presets)
        if res not in resolutions:
            resolutions.append(res)

        f_ssaa = self.ssaa_factor_var.get()
        flt_ssaa = self.ssaa_filter_var.get()
        total_files = len(resolutions) * 3

        self.root.config(cursor="watch")
        self.root.update_idletasks()
        report_lines = [f"Exportados {total_files} PNGs | Primitivas: {len(self.scene)}\n"]
        try:
            for rw, rh in resolutions:
                report_lines.append(f"[{rw} × {rh} px]")
                configs = [
                    ("none",     f"{rw}x{rh}_01_sem_aa.png",                    "Sem Antialiasing"),
                    ("ssaa",     f"{rw}x{rh}_02_ssaa_{f_ssaa}x_{flt_ssaa}.png", f"SSAA {f_ssaa}x ({flt_ssaa})"),
                    ("weighted", f"{rw}x{rh}_03_media_ponderada_3x3.png",       "Média Ponderada (3×3)"),
                ]
                for mode_key, filename, label in configs:
                    fb, ms, buf_desc, mem_kb = self._render_mode(mode_key, rw, rh)
                    save_framebuffer_png(fb, os.path.join(folder, filename))
                    report_lines.append(
                        f"  • {label:<22}: {ms:8.2f} ms | Buffer: {buf_desc} (~{mem_kb:.1f} KB)"
                    )
                    self.root.update_idletasks()  #Mantém a interface responsiva durante o lote
        finally:
            self.root.config(cursor="")

        #Exibe o resumo completo dos tempos e memória para facilitar a análise no relatório
        messagebox.showinfo("Comparação Exportada", "\n".join(report_lines))


#Ponto de entrada da aplicação
if __name__ == "__main__":
    root = tk.Tk()
    app = CGApp(root)
    root.mainloop()