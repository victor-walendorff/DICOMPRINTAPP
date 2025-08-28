# main_app.py - VERSÃO RESPONSIVA CORRIGIDA (FINAL)
import customtkinter as ctk
import json
import queue
import datetime
from tkinter import messagebox
from dicom_server import DicomServerThread

class App(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Servidor de Impressão DICOM v1.3 - Responsivo")
        self.geometry("1024x720")
        self.minsize(800, 600) # Define um tamanho mínimo para a janela
        ctk.set_appearance_mode("dark")
        
        # --- Variáveis de Estado ---
        self.config = {}
        self.server_thread = None
        self.log_queue = queue.Queue()
        self.selected_aet = None

        # --- Layout Principal Responsivo ---
        # A coluna 1 (direita) e a linha 0 (topo, onde fica o formulário) devem se expandir
        self.grid_columnconfigure(1, weight=1) 
        self.grid_rowconfigure(0, weight=1)    
        # A linha 1 (onde fica o log) não precisa de peso extra, mas queremos que ela mantenha uma altura mínima

        # --- Chamada para construir a interface ---
        self.create_widgets()

        # --- Inicialização ---
        self.load_config()
        self.update_log_widget()
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        # --- LÓGICA DE INÍCIO AUTOMÁTICO ---
        # Verificamos a configuração DEPOIS que a interface já foi criada
        if self.config.get("servidor", {}).get("iniciar_automaticamente", False):
            self.log_message("INFO: Início automático ativado. Iniciando o servidor...")
            self.start_service()

    def create_widgets(self):
        # --- Frame Esquerdo (Lista de Máquinas) ---
        self.frame_left = ctk.CTkFrame(self, width=280) # Largura inicial fixa
        self.frame_left.grid(row=0, column=0, rowspan=2, padx=10, pady=10, sticky="nswe")
        # A linha 1 dentro do frame_left (onde está a lista de botões) deve expandir verticalmente
        self.frame_left.grid_rowconfigure(1, weight=1)

        self.label_maquinas = ctk.CTkLabel(self.frame_left, text="Máquinas Config.", font=ctk.CTkFont(size=20, weight="bold"))
        self.label_maquinas.grid(row=0, column=0, padx=20, pady=20)
        
        # Frame scrollável para a lista de máquinas
        self.machine_list_frame = ctk.CTkScrollableFrame(self.frame_left, label_text="")
        self.machine_list_frame.grid(row=1, column=0, padx=10, pady=10, sticky="nswe")
        self.machine_buttons = {}

        # --- Frame Direito (Contêiner para o Formulário e Log) ---
        self.frame_right = ctk.CTkFrame(self)
        self.frame_right.grid(row=0, column=1, padx=(0, 10), pady=10, sticky="nswe")
        # Coluna 0 do frame_right (onde está o form_frame) deve expandir horizontalmente
        self.frame_right.grid_columnconfigure(0, weight=1)
        # Linha 0 do frame_right (onde está o form_frame) deve expandir verticalmente
        self.frame_right.grid_rowconfigure(0, weight=1)

        # --- Formulário dentro do Frame Direito ---
        form_frame = ctk.CTkFrame(self.frame_right, fg_color="transparent")
        form_frame.grid(row=0, column=0, padx=20, pady=10, sticky="nswe")
        # A coluna 0 do form_frame deve expandir para os campos de entrada esticarem
        form_frame.grid_columnconfigure(0, weight=1) 
        
        title_font = ctk.CTkFont(size=18, weight="bold")

        # --- Widgets do Formulário ---
        ctk.CTkLabel(form_frame, text="Configuração do Servidor", font=title_font).pack(pady=(0, 15), anchor="w")
        ctk.CTkLabel(form_frame, text="AE Title do Servidor:").pack(anchor="w")
        self.server_aet_entry = ctk.CTkEntry(form_frame)
        self.server_aet_entry.pack(fill="x", pady=(0, 10), ipady=4) # fill="x" para esticar horizontalmente
        ctk.CTkLabel(form_frame, text="Porta do Servidor:").pack(anchor="w")
        self.server_port_entry = ctk.CTkEntry(form_frame)
        self.server_port_entry.pack(fill="x", pady=(0, 10), ipady=4) # fill="x" para esticar horizontalmente

        self.autostart_var = ctk.StringVar(value="off")
        self.autostart_checkbox = ctk.CTkCheckBox(form_frame, text="Iniciar servidor automaticamente ao abrir o aplicativo",
                                                  variable=self.autostart_var, onvalue="on", offvalue="off")
        self.autostart_checkbox.pack(pady=(5, 20), anchor="w")

        ctk.CTkLabel(form_frame, text="Configuração da Máquina", font=title_font).pack(pady=(10, 15), anchor="w")
        ctk.CTkLabel(form_frame, text="AE Title da Máquina (identificador único):").pack(anchor="w")
        self.machine_aet_entry = ctk.CTkEntry(form_frame)
        self.machine_aet_entry.pack(fill="x", pady=(0, 10), ipady=4) # fill="x" para esticar horizontalmente
        ctk.CTkLabel(form_frame, text="Descrição (Ex: Tomógrafo Sala 1):").pack(anchor="w")
        self.machine_desc_entry = ctk.CTkEntry(form_frame)
        self.machine_desc_entry.pack(fill="x", pady=(0, 10), ipady=4) # fill="x" para esticar horizontalmente
        ctk.CTkLabel(form_frame, text="Nome da Impressora no Sistema:").pack(anchor="w")
        self.machine_printer_entry = ctk.CTkEntry(form_frame)
        self.machine_printer_entry.pack(fill="x", pady=(0, 10), ipady=4) # fill="x" para esticar horizontalmente
        ctk.CTkLabel(form_frame, text="Tamanho do Papel:").pack(anchor="w")
        self.machine_paper_option = ctk.CTkOptionMenu(form_frame, values=["A4", "A3", "LETTER"])
        self.machine_paper_option.pack(fill="x", pady=(0, 20), ipady=4) # fill="x" para esticar horizontalmente

        action_button_frame = ctk.CTkFrame(form_frame, fg_color="transparent")
        action_button_frame.pack(fill="x", pady=(20, 0))
        self.save_button = ctk.CTkButton(action_button_frame, text="Salvar Alterações", command=self.save_config)
        self.save_button.pack(side="left", padx=(0, 10))
        self.new_button = ctk.CTkButton(action_button_frame, text="Adicionar Nova", command=self.clear_form_for_new)
        self.new_button.pack(side="left", padx=10)
        self.delete_button = ctk.CTkButton(action_button_frame, text="Excluir Selecionada", fg_color="#D32F2F", hover_color="#B71C1C", command=self.delete_selected_machine)
        self.delete_button.pack(side="left", padx=10)

        # Botões de controle de servidor
        control_button_frame = ctk.CTkFrame(form_frame, fg_color="transparent")
        control_button_frame.pack(fill="x", pady=(30, 0), side="bottom")
        self.start_button = ctk.CTkButton(control_button_frame, text="Iniciar Servidor", command=self.start_service, height=40, font=ctk.CTkFont(size=14, weight="bold"), fg_color="#2E7D32", hover_color="#1B5E20")
        self.start_button.pack(side="left", expand=True, padx=(0,5), fill="x")
        self.stop_button = ctk.CTkButton(control_button_frame, text="Parar Servidor", command=self.stop_service, state="disabled", height=40, font=ctk.CTkFont(size=14, weight="bold"), fg_color="#D84315", hover_color="#BF360C")
        self.stop_button.pack(side="left", expand=True, padx=(5,0), fill="x")

        # --- Frame do Log e Status ---
        self.bottom_frame = ctk.CTkFrame(self)
        self.bottom_frame.grid(row=1, column=1, padx=(0, 10), pady=10, sticky="nswe")
        # A coluna 0 do bottom_frame (onde está o log_textbox) deve expandir horizontalmente
        self.bottom_frame.grid_columnconfigure(0, weight=1)
        # A linha 0 do bottom_frame (onde está o log_textbox) deve expandir verticalmente
        self.bottom_frame.grid_rowconfigure(0, weight=1) 

        self.log_textbox = ctk.CTkTextbox(self.bottom_frame, height=120)
        self.log_textbox.grid(row=0, column=0, sticky="nswe") # sticky="nswe" para o log esticar em todas as direções
        self.log_textbox.configure(state="disabled")

        self.status_bar = ctk.CTkFrame(self.bottom_frame, height=30, corner_radius=5)
        self.status_bar.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        self.status_label = ctk.CTkLabel(self.status_bar, text="Servidor Parado", font=ctk.CTkFont(weight="bold"), text_color="gray")
        self.status_label.pack(side="left", padx=10)
    
    # --- As demais funções permanecem as mesmas ---
    def load_config(self, show_message=True):
        try:
            with open("config.json", "r", encoding='utf-8') as f: self.config = json.load(f)
            self.update_maquinas_list(); self.populate_server_form(); self.clear_form_for_new()
            if show_message: self.log_message("SUCESSO: Configuração 'config.json' carregada.")
        except (FileNotFoundError, json.JSONDecodeError) as e:
            self.log_message(f"ERRO ao carregar config.json: {e}"); self.config = {"servidor": {}, "maquinas": {}, "configuracao_padrao": {}}
    def save_config(self):
        server_port_str = self.server_port_entry.get()
        if not server_port_str.isdigit(): messagebox.showerror("Erro de Validação", "A porta do servidor deve ser um número."); return
        self.config['servidor']['ae_title'] = self.server_aet_entry.get()
        self.config['servidor']['porta'] = int(server_port_str)
        self.config['servidor']['iniciar_automaticamente'] = (self.autostart_var.get() == "on")

        current_aet = self.machine_aet_entry.get()
        if not current_aet: messagebox.showerror("Erro", "O 'AE Title da Máquina' não pode estar vazio."); return
        if self.selected_aet and self.selected_aet != current_aet: del self.config['maquinas'][self.selected_aet]
        self.config['maquinas'][current_aet] = {"descricao": self.machine_desc_entry.get(), "impressora": self.machine_printer_entry.get(), "tamanho_papel": self.machine_paper_option.get()}
        try:
            with open("config.json", "w", encoding='utf-8') as f: json.dump(self.config, f, indent=4)
            self.log_message("SUCESSO: Configurações salvas em config.json.")
        except Exception as e:
            self.log_message(f"ERRO ao salvar config.json: {e}"); messagebox.showerror("Erro de Salvamento", f"Não foi possível salvar.\n{e}")
        self.load_config(show_message=False); self.select_machine_by_aet(current_aet)
    def update_maquinas_list(self):
        for widget in self.machine_list_frame.winfo_children(): widget.destroy()
        self.machine_buttons = {}
        for aet in sorted(self.config.get('maquinas', {}).keys()):
            button = ctk.CTkButton(self.machine_list_frame, text=aet, fg_color="transparent", anchor="w", command=lambda a=aet: self.select_machine_by_aet(a)); button.pack(fill="x", pady=2); self.machine_buttons[aet] = button
    def select_machine_by_aet(self, aet):
        self.selected_aet = aet
        for btn_aet, button in self.machine_buttons.items(): button.configure(fg_color="transparent" if btn_aet != aet else "#3B8ED0")
        details = self.config['maquinas'].get(aet, {})
        self.machine_aet_entry.delete(0, "end"); self.machine_aet_entry.insert(0, aet)
        self.machine_desc_entry.delete(0, "end"); self.machine_desc_entry.insert(0, details.get("descricao", ""))
        self.machine_printer_entry.delete(0, "end"); self.machine_printer_entry.insert(0, details.get("impressora", ""))
        self.machine_paper_option.set(details.get("tamanho_papel", "A4"))
    def populate_server_form(self):
        server_conf = self.config.get('servidor', {})
        self.server_aet_entry.delete(0, "end"); self.server_aet_entry.insert(0, server_conf.get('ae_title', 'DICOM_PRINT_GW'))
        self.server_port_entry.delete(0, "end"); self.server_port_entry.insert(0, str(server_conf.get('porta', '11112')))
        
        if server_conf.get("iniciar_automaticamente", False):
            self.autostart_var.set("on")
        else:
            self.autostart_var.set("off")

    def clear_form_for_new(self):
        self.selected_aet = None; self.machine_aet_entry.delete(0, "end"); self.machine_desc_entry.delete(0, "end"); self.machine_printer_entry.delete(0, "end"); self.machine_paper_option.set("A4")
        for button in self.machine_buttons.values(): button.configure(fg_color="transparent")
        self.machine_aet_entry.focus()
    def delete_selected_machine(self):
        if not self.selected_aet: messagebox.showwarning("Aviso", "Nenhuma máquina selecionada."); return
        if messagebox.askyesno("Confirmar Exclusão", f"Tem certeza que deseja excluir a máquina '{self.selected_aet}'?"): del self.config['maquinas'][self.selected_aet]; self.save_config()
    def log_message(self, message):
        timestamp = datetime.datetime.now().strftime('%H:%M:%S'); self.log_textbox.configure(state="normal"); self.log_textbox.insert("end", f"[{timestamp}] {message}\n"); self.log_textbox.see("end"); self.log_textbox.configure(state="disabled")
    def update_log_widget(self):
        while not self.log_queue.empty(): message = self.log_queue.get_nowait(); self.log_message(message)
        self.after(200, self.update_log_widget)
    def start_service(self):
        if self.server_thread and self.server_thread.is_alive(): self.log_message("AVISO: Servidor já está em execução."); return
        self.save_config(); self.load_config(show_message=False)
        self.server_thread = DicomServerThread(self.config, self.log_queue); self.server_thread.start()
        self.start_button.configure(state="disabled"); self.stop_button.configure(state="normal"); self.status_label.configure(text="Servidor Rodando", text_color="#66BB6A")
    def stop_service(self):
        if self.server_thread and self.server_thread.is_alive(): self.server_thread.stop(); self.server_thread.join()
        self.start_button.configure(state="normal"); self.stop_button.configure(state="disabled"); self.status_label.configure(text="Servidor Parado", text_color="gray"); self.log_message("INFO: Servidor parado pelo usuário.")
    def on_closing(self):
        self.stop_service(); self.destroy()

if __name__ == "__main__":
    app = App()
    app.mainloop()