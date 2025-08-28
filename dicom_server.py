# dicom_server.py
import threading
import os
import subprocess
import tempfile
import numpy as np
from PIL import Image
from pydicom import dcmread
from pynetdicom import AE, AllStoragePresentationContexts, evt
from reportlab.lib.pagesizes import A3, A4, letter
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

# Dicionário para converter a string do JSON no objeto de página do reportlab
TAMANHOS_DE_PAPEL = { "A4": A4, "A3": A3, "LETTER": letter }

# --- FUNÇÕES DE PROCESSAMENTO E IMPRESSÃO ---

def aplicar_janelamento(ds):
    """Aplica o janelamento (Window/Level) para obter a imagem visualmente correta."""
    pixel_array = ds.pixel_array.astype(float)
    
    # Tenta obter os valores de Window Center e Width do DICOM. Se não existirem, calcula valores razoáveis.
    window_center_val = ds.get('WindowCenter', None)
    window_width_val = ds.get('WindowWidth', None)
    
    window_center = window_center_val[0] if isinstance(window_center_val, list) else window_center_val or np.median(pixel_array)
    window_width = window_width_val[0] if isinstance(window_width_val, list) else window_width_val or np.std(pixel_array) * 4

    y_min, y_max = 0, 255
    x_min = window_center - window_width / 2.0
    x_max = window_center + window_width / 2.0
    
    pixel_array = np.clip(pixel_array, x_min, x_max)
    pixel_array = ((pixel_array - x_min) / (x_max - x_min)) * (y_max - y_min) + y_min
    
    if ds.PhotometricInterpretation == "MONOCHROME1":
        pixel_array = y_max - pixel_array
        
    return Image.fromarray(pixel_array.astype(np.uint8))

def gerar_pdf_e_imprimir(ds, img, config_impressao, log_queue):
    """Cria um PDF com cabeçalho/rodapé, insere a imagem e envia para a impressora."""
    pagesize_str = config_impressao['tamanho_papel']
    pagesize_obj = TAMANHOS_DE_PAPEL.get(pagesize_str.upper(), A4) # Usa A4 como padrão se o valor for inválido
    printer_to_use = config_impressao['impressora']
    
    # Cria um arquivo PDF temporário de forma segura
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as pdf_file:
        pdf_path = pdf_file.name
        
        c = canvas.Canvas(pdf_path, pagesize=pagesize_obj)
        width, height = pagesize_obj
        
        # --- Desenha o Cabeçalho do PDF ---
        c.setFont("Helvetica", 10)
        c.drawString(2 * cm, height - 2 * cm, f"Paciente: {ds.PatientName}")
        c.drawString(2 * cm, height - 2.5 * cm, f"ID do Paciente: {ds.PatientID}")
        c.drawString(width - 5 * cm, height - 2 * cm, f"Data do Estudo: {ds.StudyDate}")
        c.line(2 * cm, height - 3 * cm, width - 2 * cm, height - 3 * cm)

        # --- Insere a Imagem Centralizada ---
        img_margin_h, img_margin_v = 4 * cm, 5 * cm
        img_area_width = width - img_margin_h
        img_area_height = height - img_margin_v
        c.drawImage(ImageReader(img), 2 * cm, 2.5 * cm, width=img_area_width, height=img_area_height, preserveAspectRatio=True, anchor='c')
        
        c.save()
        log_queue.put(f"INFO: PDF temporário criado em '{os.path.basename(pdf_path)}'.")
    
    try:
        log_queue.put(f"INFO: Enviando para a impressora '{printer_to_use}'...")
        if os.name == 'nt': # Windows
            # O comando 'print' é mais robusto para automação
            subprocess.run(['print', '/d:' + printer_to_use, pdf_path], check=True, shell=True)
        else: # Linux ou macOS
            subprocess.run(['lp', '-d', printer_to_use, pdf_path], check=True)
        log_queue.put("SUCESSO: Impressão enviada para a fila do sistema.")
    except Exception as e:
        log_queue.put(f"ERRO ao imprimir: {e}")
    finally:
        # Limpeza do arquivo temporário
        os.remove(pdf_path)
        log_queue.put(f"INFO: Arquivo temporário '{os.path.basename(pdf_path)}' removido.")

# --- CLASSE DO SERVIDOR QUE RODA EM SEGUNDO PLANO ---
class DicomServerThread(threading.Thread):
    def __init__(self, config, log_queue):
        super().__init__()
        self.config = config
        self.log_queue = log_queue
        self.ae = AE(ae_title=self.config['servidor']['ae_title'].encode('utf-8'))
        self.ae.supported_contexts = AllStoragePresentationContexts
        self.server = None

    def handle_store(self, event):
        """Esta função é chamada para cada imagem recebida."""
        calling_ae_title = event.assoc.requestor.ae_title.strip()
        ds = event.dataset
        self.log_queue.put(f"INFO: Imagem recebida de '{calling_ae_title}' ({ds.PatientName}).")
        
        config_impressao = self.config['maquinas'].get(calling_ae_title, self.config['configuracao_padrao'])
        
        try:
            imagem_processada = aplicar_janelamento(ds)
            gerar_pdf_e_imprimir(ds, imagem_processada, config_impressao, self.log_queue)
            return 0x0000 # Status de Sucesso DICOM
        except Exception as e:
            self.log_queue.put(f"ERRO: Falha ao processar a imagem. Detalhes: {e}")
            return 0xA700 # Status de Erro DICOM

    def run(self):
        """Inicia o servidor quando a thread começa."""
        port = self.config['servidor']['porta']
        handlers = [(evt.EVT_C_STORE, self.handle_store)]
        
        self.log_queue.put(f"INFO: Servidor DICOM iniciando na porta {port}...")
        try:
            self.server = self.ae.start_server(('', port), block=False, evt_handlers=handlers)
            self.log_queue.put(f"SUCESSO: Servidor online. AE Title: {self.config['servidor']['ae_title']}")
            
            # Mantém a thread viva enquanto o servidor estiver rodando
            while self.server.is_alive():
                self.server.join(0.1)
        except Exception as e:
            self.log_queue.put(f"ERRO CRÍTICO: Não foi possível iniciar o servidor na porta {port}. Verifique se a porta já está em uso.")

    def stop(self):
        """Para o servidor de forma graciosa."""
        if self.server and self.server.is_alive():
            self.log_queue.put("INFO: Solicitando parada do servidor DICOM...")
            self.server.shutdown()
            self.log_queue.put("SUCESSO: Servidor DICOM foi parado.")