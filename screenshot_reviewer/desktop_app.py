import os
import sys
import socket
import threading
import time
from pathlib import Path

CURRENT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(CURRENT_DIR))

import app
import webview

def is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('127.0.0.1', port)) == 0

def start_backend():
    app.run_server(port=5050)

def main():
    # Inicia o servidor apenas se já não estiver ativo
    if not is_port_in_use(5050):
        server_thread = threading.Thread(target=start_backend, daemon=True)
        server_thread.start()
        time.sleep(0.4)

    # Abre a janela desktop nativa do Windows (WebView2)
    webview.create_window(
        title='Obsidian Zen Reviewer',
        url='http://localhost:5050',
        width=1400,
        height=900,
        min_size=(1024, 700),
        background_color='#0d0d0f',
        text_select=True,
    )
    
    webview.start(private_mode=False)

if __name__ == '__main__':
    main()
