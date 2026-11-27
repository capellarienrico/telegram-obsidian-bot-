import os
import sys
import json
import re
import shutil
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from typing import Dict, Any, List

# Adiciona o diretório pai para importar config e processor
CURRENT_DIR = Path(__file__).resolve().parent
PARENT_DIR = CURRENT_DIR.parent
sys.path.insert(0, str(PARENT_DIR))

import config
import processor

STAGING_DIR = Path(r"C:\Users\User\Downloads\photos_review_staging")
VAULT_DIR = Path(config.default_vault)
STATE_FILE = CURRENT_DIR / "state.json"

VAULT_FOLDERS = [
    "Gastronomia & Receitas",
    "Compras & Brechós",
    "Perfumes",
    "Livros & Leituras",
    "Cinema & Séries",
    "Saúde Mental & Bem-estar",
    "Trabalho & Carreira",
    "IA & Tecnologia",
    "Estudos & Referências",
    "Jogos & Lazer",
    "Finanças",
    "00 - Inbox",
]

def load_state() -> Dict[str, Any]:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"reviews": {}}

def save_state(state: Dict[str, Any]):
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")

def get_app_name(filename: str) -> str:
    m = re.search(r'com\.([a-zA-Z0-9_\.]+)', filename)
    if m:
        name = m.group(1).replace('.android', '').replace('.jpg', '').replace('.png', '')
        if 'instagram' in name: return 'Instagram'
        if 'twitter' in name: return 'Twitter / X'
        if 'musically' in name or 'tiktok' in name: return 'TikTok'
        if 'whatsapp' in name: return 'WhatsApp'
        if 'chrome' in name: return 'Chrome'
        if 'spotify' in name: return 'Spotify'
        if 'etrade' in name or 'nu.production' in name: return 'Finanças / Banco'
        if 'mercadolibre' in name or 'shopee' in name: return 'Compras'
        return name.title()
    if 'Google' in filename: return 'Google'
    if 'Infinite Painter' in filename: return 'Arte / Desenho'
    return 'Outros'

def list_all_screenshots() -> List[Dict[str, Any]]:
    state = load_state()
    reviews = state.get("reviews", {})
    
    files = [f for f in STAGING_DIR.rglob("*") if f.is_file() and "screenshot" in f.name.lower()]
    # Ordena pelos mais recentes primeiro
    files.sort(key=lambda x: x.stat().st_mtime, reverse=True)
    
    results = []
    for f in files:
        rel_path = f.relative_to(STAGING_DIR).as_posix()
        rev = reviews.get(rel_path, {})
        results.append({
            "rel_path": rel_path,
            "filename": f.name,
            "app": get_app_name(f.name),
            "size_kb": round(f.stat().st_size / 1024, 1),
            "status": rev.get("status", "pending_analysis"),
            "analysis": rev.get("analysis", None),
        })
    return results

class ReviewHandler(BaseHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path == "/" or path == "/index.html":
            html_file = CURRENT_DIR / "static" / "index.html"
            content = html_file.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(content)
            return

        if path == "/api/screenshots":
            data = list_all_screenshots()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(data, ensure_ascii=False).encode("utf-8"))
            return

        if path == "/api/folders":
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(VAULT_FOLDERS, ensure_ascii=False).encode("utf-8"))
            return

        if path == "/image":
            rel_path = query.get("path", [None])[0]
            if not rel_path:
                self.send_error(400, "Missing path parameter")
                return
            
            img_file = STAGING_DIR / rel_path
            if not img_file.exists():
                self.send_error(404, "Image not found")
                return

            ext = img_file.suffix.lower()
            mime = "image/jpeg" if ext in ('.jpg', '.jpeg') else "image/png"
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            self.wfile.write(img_file.read_bytes())
            return

        self.send_error(404, "Endpoint not found")

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length > 0 else b"{}"
        try:
            payload = json.loads(body.decode("utf-8"))
        except Exception:
            payload = {}

        if path == "/api/analyze":
            rel_path = payload.get("rel_path")
            if not rel_path:
                self.send_error(400, "Missing rel_path")
                return

            img_file = STAGING_DIR / rel_path
            if not img_file.exists():
                self.send_error(404, "File not found")
                return

            try:
                img_bytes = img_file.read_bytes()
                mime = "image/jpeg" if img_file.suffix.lower() in ('.jpg', '.jpeg') else "image/png"
                
                analysis = processor.process_with_gemini(
                    content_type="captura de tela / print do celular",
                    text_prompt=(
                        "Analise esta captura de tela com atenção. Faça OCR dos textos principais. "
                        "Determine a categoria e a pasta mais apropriada. Extraia um resumo e tarefas/ações."
                    ),
                    media_bytes=img_bytes,
                    mime_type=mime,
                )

                state = load_state()
                reviews = state.setdefault("reviews", {})
                reviews[rel_path] = {
                    "status": "analyzed",
                    "analysis": analysis,
                }
                save_state(state)

                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps({"success": True, "analysis": analysis}, ensure_ascii=False).encode("utf-8"))
                return
            except Exception as e:
                self.send_response(500)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                return

        if path == "/api/update_status":
            rel_path = payload.get("rel_path")
            new_status = payload.get("status")  # "approved", "rejected", "analyzed"
            custom_analysis = payload.get("analysis")

            if not rel_path or not new_status:
                self.send_error(400, "Missing rel_path or status")
                return

            state = load_state()
            reviews = state.setdefault("reviews", {})
            cur = reviews.setdefault(rel_path, {})
            cur["status"] = new_status
            if custom_analysis:
                cur["analysis"] = custom_analysis
            save_state(state)

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"success": True}).encode("utf-8"))
            return

        if path == "/api/sync_approved":
            state = load_state()
            reviews = state.get("reviews", {})
            approved = [(p, d) for p, d in reviews.items() if d.get("status") == "approved" and d.get("analysis")]

            synced_count = 0
            errors = []

            for rel_path, data in approved:
                img_file = STAGING_DIR / rel_path
                if not img_file.exists():
                    continue

                analysis = data["analysis"]
                img_bytes = img_file.read_bytes()
                now_str = processor.datetime.now().strftime("%Y%m%d_%H%M%S")
                att_name = f"print_{now_str}_{img_file.name[-10:]}"
                rel_att = f"{config.INBOX_SUBFOLDER}/attachments/{att_name}"

                try:
                    file_path, title, folder = processor.create_obsidian_note(
                        analysis=analysis,
                        entry_type="screenshot",
                        attachment_rel_path=rel_att,
                        attachment_bytes=img_bytes,
                        attachment_filename=att_name,
                    )
                    data["status"] = "synced"
                    data["synced_path"] = file_path
                    synced_count += 1
                except Exception as e:
                    errors.append(f"{img_file.name}: {str(e)}")

            save_state(state)

            # Se estiver em modo local, faz git commit e push automaticamente
            if not config.GITHUB_TOKEN and synced_count > 0:
                try:
                    os.system(f'cd "{VAULT_DIR}" && git add . && git commit -m "feat(screenshots): add {synced_count} approved notes" && git push origin main')
                except Exception:
                    pass

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"success": True, "synced_count": synced_count, "errors": errors}).encode("utf-8"))
            return

        self.send_error(404, "Endpoint not found")

def run_server(port=5050):
    server = HTTPServer(("127.0.0.1", port), ReviewHandler)
    print(f"🚀 Painel de Revisão ativo em: http://localhost:{port}")
    server.serve_forever()

if __name__ == "__main__":
    run_server()
