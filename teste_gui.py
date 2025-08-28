# teste_gui.py
import customtkinter as ctk
from PIL import Image
import os

print("Iniciando Teste 2: Carregamento de Ícone...")

try:
    app = ctk.CTk()
    app.title("Teste com Ícone")
    app.geometry("400x300")

    # Vamos tentar carregar apenas UM ícone para isolar o problema
    assets_path = os.path.join(os.path.dirname(os.path.realpath(__file__)), "assets")
    
    # Mensagem de depuração para vermos o caminho
    print(f"Procurando pelo arquivo 'save.png' no caminho: {assets_path}")
    
    icon_path = os.path.join(assets_path, "save.png")
    
    # Verifica se o arquivo realmente existe antes de tentar abrir
    if not os.path.exists(icon_path):
        print(f"ERRO: O arquivo de ícone não foi encontrado em '{icon_path}'")
    else:
        save_icon = ctk.CTkImage(Image.open(icon_path))
        print("Ícone 'save.png' carregado com sucesso!")
        
        button = ctk.CTkButton(app, text="Botão com Ícone", image=save_icon)
        button.pack(pady=50)

    app.mainloop()

except Exception as e:
    print(f"Ocorreu um erro que impediu a abertura da janela: {e}")
    import traceback
    traceback.print_exc()