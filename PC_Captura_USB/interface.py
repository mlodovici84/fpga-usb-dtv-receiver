"""Aquisição USB e leitura de arquivos da V54."""
import json
import queue
import threading
import time
import captura
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from analise import analisar, TAMANHO


def percentual(erros, quantidade):
    # Sem pacotes para verificar, mostrar 0% daria a impressão de que está tudo certo.
    if not quantidade:
        return '—'
    return f'{100 * erros / quantidade:.5f}%'.replace('.', ',')


def telemetria(arquivo):
    # A V54 salva o relatório ao lado do binário, por exemplo RAW_01.bin.json.
    relatorio = Path(str(arquivo) + '.json')
    if not relatorio.is_file():
        return [], [], 'Sem relatório da captura'
    try:
        info = json.loads(relatorio.read_text(encoding='utf-8-sig'))
        if info.get('saved_bytes', arquivo.stat().st_size) != arquivo.stat().st_size:
            return [], [], 'Tamanho diferente do registrado no JSON'
        fifo = [(r['t_s'], r['peak']) for r in info.get('uart', [])]
        usb = []
        tempo = fim = 0
        if 'usb_samples' in info:
            usb = [(r['seconds'], r['MB_s']) for r in info['usb_samples']]
        for r in info.get('ts204_windows', []) if 'usb_samples' not in info else []:
            # A diferença entre os totais gravados dá os bytes de cada intervalo.
            dt = r['seconds'] - tempo
            if dt > 0:
                usb.append((r['seconds'], (r['end'] - fim) / dt / 1e6))
                tempo, fim = r['seconds'], r['end']
        media = info.get('mean_MB_s')
        texto = f'USB médio {media:.3f} MB/s' if media is not None else 'Sem média USB'
        return usb, fifo, texto
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return [], [], 'Não consegui ler o JSON'


def grafico(tela, pontos, cor, unidade, aviso):
    # Cada ponto tem uma posição no eixo x e um valor no eixo y.
    tela.delete('all')
    largura = tela.winfo_width()
    altura = tela.winfo_height()
    valores = [y for x, y in pontos if y is not None]
    if not valores:
        tela.create_text(largura / 2, altura / 2, text=aviso, fill='#526579')
        return
    direita = largura - 22
    base = altura - 27
    xmax = max(pontos[-1][0], 0.001)
    ymax = max(valores) or 1
    for parte in (0, 0.5, 1):
        y = base - parte * (base - 15)
        tela.create_line(75, y, direita, y, fill='#dce4eb')
        tela.create_text(68, y, text=f'{parte * ymax:.4g}', anchor='e')
    tela.create_text(75, base + 14, text='0', anchor='w')
    tela.create_text(direita, base + 14, text=f'{xmax:.4g} {unidade}', anchor='e')
    ultimo = None
    for x, valor in pontos:
        if valor is None:       # Deixo um espaço quando o bloco só tem pacotes nulos.
            ultimo = None
            continue
        px = 75 + (direita - 75) * x / xmax
        py = base - (base - 15) * valor / ymax
        if ultimo is not None:
            tela.create_line(*ultimo, px, py, fill=cor, width=2)
        tela.create_oval(px-2, py-2, px+2, py+2, fill=cor, outline='')
        ultimo = px, py


def redesenhar(event=None):
    grafico(telas[0], rs, '#b54622', 'MB', 'Sem pacotes não nulos')
    grafico(telas[1], usb, '#1260a0', 's', 'Sem medições USB')
    grafico(telas[2], fifo, '#007b70', 's', 'Sem registros UART')


def abrir():
    global leitura, usb, fifo
    nome = filedialog.askopenfilename(filetypes=[('Captura TS204', '*.bin *.raw *.ts *.ts204'),
                                                ('Todos', '*.*')])
    if not nome:
        return
    arquivo = Path(nome)
    usb, fifo, media = telemetria(arquivo)
    titulo.set(f'{arquivo.name}   •   {media}')
    rs.clear()
    for campo in campos:
        campo.set('—')
    barra['value'] = 0
    estado.set('Procurando sincronismo…')
    ocupar(True)
    status_fifo.set('Dados do relatório da captura')
    leitura = analisar(arquivo)
    redesenhar()
    janela.after(10, proximo)


def encerrar(texto):
    global leitura
    leitura.close()
    leitura = None
    estado.set(texto)
    ocupar(False)
    redesenhar()


def proximo():
    # Leio um bloco por vez para poder mexer na janela durante a análise.
    global resumo
    if leitura is None:
        return
    try:
        r = next(leitura)
    except StopIteration:
        barra['value'] = 100
        encerrar('Concluído   •   ' + resumo)
        return
    except (OSError, ValueError, OverflowError) as erro:
        encerrar('Análise interrompida')
        messagebox.showerror('Leitura', str(erro))
        return

    indicadores(r)
    barra['value'] = 100 * r['pos'] / r['tamanho']
    fora = r['tamanho'] - TAMANHO * (r['total'] + r['nulos'])
    resumo = f'{fora} bytes fora dos pacotes sincronizados'
    estado.set(f"Lidos {r['pos']/1e6:.2f} de {r['tamanho']/1e6:.2f} MB")
    if len(rs) == 1 or len(rs) % 10 == 0:
        redesenhar()
    janela.after(1, proximo)


def listar():
    # Confiro o índice, a localização e o serial antes de abrir uma FTDI.
    try:
        itens = []
        for i, d in enumerate(captura.dispositivos()):
            itens.append(f"{i}   |   {d.get('serial')}   |   {d.get('description')}   |   Local {d.get('location')}")
        from serial.tools import list_ports
        portas = ', '.join(p.device for p in list_ports.comports())
        messagebox.showinfo('FTDI e UART', ('\n'.join(itens) or 'Nenhuma FTDI') +
                            '\n\nPortas COM disponíveis: ' + (portas or 'nenhuma'))
    except Exception as erro:
        messagebox.showerror('FTDI', f'{erro}\nConfira as dependências e o driver D2XX.')


def executar(opcoes):
    # Só a janela principal mexe nos widgets. O restante envia mensagens pela fila.
    try:
        resultado = captura.capturar(opcoes, pedido, lambda tipo, r: eventos.put((tipo, r)))
        eventos.put(('fim', resultado))
    except Exception as erro:
        eventos.put(('erro', str(erro)))


def iniciar():
    global pedido, duracao
    try:
        duracao = float(segundos.get().replace(',', '.'))
        if not 0 < duracao < float('inf'):
            raise ValueError('Duração inválida.')
        opcao = {'Serial': '--serial', 'Índice': '--index', 'Local': '--loc-id'}[modo.get()]
        valor = dispositivo.get().strip()
        if not valor:
            raise ValueError('Indique o canal A.')
        if opcao != '--serial':
            valor = str(int(valor, 0))
            if int(valor) < 0:
                raise ValueError('Identificador inválido.')
        pasta = Path(destino.get()).expanduser().resolve()
        pasta.mkdir(parents=True, exist_ok=True)
    except (OSError, ValueError) as erro:
        messagebox.showerror('Configuração', str(erro))
        return
    arquivo = pasta / time.strftime('RAW_V54_%Y%m%d_%H%M%S.bin')
    args = [opcao, valor, '--seconds', str(duracao), '--output', str(arquivo)]
    if porta.get().strip():
        args.extend(['--uart-port', porta.get().strip()])
    if verificar.get():
        args.append('--rs')
    if contar.get():
        args.append('--cc')
    opcoes = captura.argumentos(args)
    pedido = threading.Event()
    rs.clear()
    usb.clear()
    fifo.clear()
    for campo in campos:
        campo.set('—')
    titulo.set(arquivo.name)
    estado.set('Abrindo canal A…')
    status_fifo.set('Aguardando UART' if porta.get().strip() else 'UART desligada')
    barra['value'] = 0
    ocupar(True)
    redesenhar()
    threading.Thread(target=executar, args=(opcoes,)).start()
    janela.after(100, atualizar)


def ocupar(ativo):
    # Bloqueio mudanças de configuração até o escritor fechar o arquivo.
    for controle in controles:
        controle.config(state='disabled' if ativo else 'normal')
    modo.config(state='disabled' if ativo else 'readonly')
    parar.config(state='normal' if ativo else 'disabled')


def indicadores(r):
    taxa = percentual(r['erros'], r['total']) if r['erros'] is not None else '—'
    numeros = [r['total'], r['nulos'], r['erros'], taxa, r['cc']]
    for campo, valor in zip(campos, numeros):
        campo.set(f'{valor:,}'.replace(',', '.') if isinstance(valor, int) else valor or '—')
    local = None
    if r['bloco'] and r['falhas'] is not None:
        local = 100 * r['falhas'] / r['bloco']
    rs.append((r['pos'] / 1e6, local))


def atualizar():
    global pedido
    while not eventos.empty():
        tipo, r = eventos.get()
        if tipo == 'usb':
            usb.append((r['seconds'], r['MB_s']))
            barra['value'] = min(100, 100 * r['seconds'] / duracao)
            estado.set(f"USB   {r['MB_s']:.3f} MB/s    •    {r['received']:,} bytes    •    {r['seconds']:.1f} s")
        elif tipo == 'fifo':
            fifo.append((r['t_s'], r['peak']))
            status_fifo.set(f"FIFO {r['used']} / 16.384   •   Pico {r['peak']}   •   Perdas desde a 1ª leitura {r['delta']}")
        elif tipo == 'ts':
            indicadores(r)
        elif tipo in ('fim', 'erro'):
            pedido = None
            ocupar(False)
            redesenhar()
            if tipo == 'erro':
                estado.set('Falha na captura USB')
                messagebox.showerror('Captura USB', r)
                return
            situacao = 'Concluída' if r['completed'] else 'Interrompida'
            if r['errors']:
                situacao = 'Falha'
            estado.set(f"{situacao}   •   USB médio {r['mean_MB_s']:.3f} MB/s   •   "
                       f"{r['usb_bytes']:,} recebidos   •   {r['saved_bytes']:,} gravados   •   {r['elapsed_s']:.1f} s")
            if r['errors'] or r['warnings']:
                messagebox.showwarning('Relatório da captura', '\n'.join(r['errors'] + r['warnings']))
            return
    redesenhar()
    janela.after(200, atualizar)


def interromper():
    if pedido is not None:
        pedido.set()
        parar.config(state='disabled')
        estado.set('Gravando os últimos blocos e finalizando a análise…')
    elif leitura is not None:
        encerrar('Interrompido • resultados parciais')


def fechar():
    if pedido is None:
        janela.destroy()
    else:
        interromper()
        janela.after(300, fechar)


def escolher_pasta():
    selecionada = filedialog.askdirectory()
    if selecionada:
        destino.set(selecionada)


if __name__ == '__main__':
    janela = tk.Tk()
    janela.title('Captura V54  |  USB e análise TS204')
    janela.geometry('1050x740')
    janela.minsize(880, 650)
    leitura = None
    rs, usb, fifo = [], [], []
    titulo = tk.StringVar(value='RAW sem alteração dos bytes')
    estado = tk.StringVar(value='Pronto para captura USB')
    # A primeira linha seleciona a placa. A segunda define o destino e a análise.
    pedido = None
    eventos = queue.Queue()
    controles = []
    status_fifo = tk.StringVar(value='UART opcional')
    destino = tk.StringVar(value=str(Path.cwd() / 'capturas'))
    verificar = tk.BooleanVar(value=True)
    contar = tk.BooleanVar(value=True)
    cfg = ttk.LabelFrame(janela, text='FT2232HL  •  canal A  /  FT245 síncrono', padding=6)
    cfg.pack(fill='x', padx=10, pady=3)
    linha = ttk.Frame(cfg)
    linha.pack(fill='x')
    modo = ttk.Combobox(linha, values=['Serial', 'Índice', 'Local'], state='readonly', width=9)
    modo.current(0)
    modo.pack(side='left')

    def entrada(rotulo, padrao, largura):
        if rotulo:
            ttk.Label(linha, text=rotulo).pack(side='left', padx=4)
        campo = ttk.Entry(linha, width=largura)
        campo.insert(0, padrao)
        campo.pack(side='left', padx=4)
        controles.append(campo)
        return campo

    dispositivo = entrada('', 'FT2232HLA', 17)
    segundos = entrada('Duração (s)', '60', 7)
    porta = entrada('UART opcional', '', 8)
    lista = ttk.Button(linha, text='Listar FTDI e COM', command=listar)
    lista.pack(side='left', padx=4)
    linha = ttk.Frame(cfg)
    linha.pack(fill='x', pady=4)
    pasta = ttk.Button(linha, text='Pasta…', command=escolher_pasta)
    pasta.pack(side='left')
    caminho = ttk.Entry(linha, textvariable=destino)
    caminho.pack(side='left', fill='x', expand=True, padx=6)
    opc_rs = ttk.Checkbutton(linha, text='Síndromes RS', variable=verificar)
    opc_cc = ttk.Checkbutton(linha, text='CC 0x0111', variable=contar)
    opc_rs.pack(side='left')
    opc_cc.pack(side='left', padx=8)
    controles.extend([lista, pasta, caminho, opc_rs, opc_cc])
    topo = ttk.Frame(janela, padding=5)
    topo.pack(fill='x')
    iniciar_usb = ttk.Button(topo, text='Iniciar captura USB', command=iniciar)
    iniciar_usb.pack(side='left', padx=5)
    parar = ttk.Button(topo, text='Parar', state='disabled', command=interromper)
    parar.pack(side='left', padx=5)
    botao = ttk.Button(topo, text='Abrir arquivo…', command=abrir)
    botao.pack(side='left', padx=5)
    controles.extend([botao, iniciar_usb])
    ttk.Label(topo, textvariable=titulo).pack(side='left')
    janela.protocol('WM_DELETE_WINDOW', fechar)
    # Os cinco quadros resumem tudo que foi lido até agora.
    faixa = ttk.Frame(janela, padding=8)
    faixa.pack(fill='x')
    campos = []
    for i, nome in enumerate(['Não nulos', 'Nulos', 'Com erro RS', 'Erro RS / não nulos', 'Erros CC 0x0111']):
        caixa = ttk.LabelFrame(faixa, text=nome, padding=8)
        caixa.grid(row=0, column=i, sticky='ew', padx=4)
        faixa.columnconfigure(i, weight=1, uniform='quadros')
        valor = tk.StringVar(value='—')
        campos.append(valor)
        ttk.Label(caixa, textvariable=valor, font=('Segoe UI', 15, 'bold')).pack()

    barra = ttk.Progressbar(janela, maximum=100)
    barra.pack(fill='x', padx=12)
    ttk.Label(janela, textvariable=estado).pack(anchor='w', padx=12, pady=5)
    ttk.Label(janela, textvariable=status_fifo).pack(anchor='w', padx=12)
    telas = []
    for nome in ['Erro RS (%) por bloco de até 10.000 pacotes • posição no arquivo',
                 'Taxa USB (MB/s) • por intervalo, estimada em relatórios antigos',
                 'Pico da FIFO (bytes) • capacidade de 16.384 bytes']:
        caixa = ttk.LabelFrame(janela, text=nome)
        caixa.pack(fill='both', expand=True, padx=12, pady=4)
        tela = tk.Canvas(caixa, bg='white', height=80, highlightthickness=0)
        tela.pack(fill='both', expand=True)
        telas.append(tela)
        tela.bind('<Configure>', redesenhar)
    janela.mainloop()
