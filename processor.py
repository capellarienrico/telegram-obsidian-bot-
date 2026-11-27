import re
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

import config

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

def sanitize_filename(title: str, max_len: int = 50) -> str:
    """Remove caracteres inválidos para nomes de arquivos no Windows."""
    clean = re.sub(r'[\\/*?:"<>|]', "", title)
    clean = clean.strip().replace("\n", " ").replace("\r", "")
    clean = re.sub(r"\s+", " ", clean)
    if not clean:
        clean = "Nota Sem Titulo"
    return clean[:max_len].strip()

SYSTEM_PROMPT = f"""Você é um assistente pessoal de Segundo Cérebro (Second Brain) integrado ao Obsidian.
Sua função é receber entradas (texto, áudio, fotos, ou posts do Instagram com comentários) e transformá-las em notas altamente estruturadas.

Se houver "Comentário do Usuário" ou instruções específicas, dê PRIORIDADE MÁXIMA a elas na estruturação das ações e do resumo!

Escolha OBRIGATORIAMENTE uma destas pastas para o campo "folder":
{json.dumps(VAULT_FOLDERS, ensure_ascii=False)}

Responda SEMPRE em formato JSON com a seguinte estrutura:
{{
  "title": "Título conciso e claro (máximo 6 palavras, sem pontuação proibida em arquivos)",
  "folder": "Uma das pastas listadas acima (ex: Gastronomia & Receitas, Compras & Brechós, etc.)",
  "tags": ["tag1", "tag2"],
  "user_note": "O comentário ou observação que o usuário fez (se houver)",
  "summary": "Resumo objetivo em tópicos com os pontos principais",
  "action_items": [
    "Item de ação ou tarefa extraída (se houver, especialmente se mencionado no comentário do usuário)"
  ],
  "full_content": "Conteúdo detalhado, receita, endereço/localização, ou transcrição formatada em Markdown com links úteis"
}}
"""

def get_gemini_client():
    if not config.GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY não foi configurada no arquivo .env!")

    try:
        from google import genai
        return genai.Client(api_key=config.GEMINI_API_KEY)
    except ImportError:
        raise ImportError("O pacote 'google-genai' não está instalado.")

def process_with_gemini(
    content_type: str,
    text_prompt: Optional[str] = None,
    media_bytes: Optional[bytes] = None,
    mime_type: Optional[str] = None,
) -> dict:
    from google.genai import types

    client = get_gemini_client()
    contents = []

    if media_bytes and mime_type:
        media_part = types.Part.from_bytes(
            data=media_bytes,
            mime_type=mime_type,
        )
        contents.append(media_part)

    prompt = f"Analise a seguinte entrada ({content_type}):\n"
    if text_prompt:
        prompt += f"{text_prompt}\n"
    prompt += "\nEstruture as informações seguindo rigorosamente o formato JSON especificado nas instruções do sistema."

    contents.append(prompt)

    candidate_models = [config.GEMINI_MODEL, "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    candidate_models = list(dict.fromkeys(candidate_models))

    last_error = None
    response = None

    for model_name in candidate_models:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    temperature=0.2,
                ),
            )
            if response and response.text:
                break
        except Exception as e:
            last_error = e
            continue

    if not response or not response.text:
        raise RuntimeError(f"Falha ao gerar resposta com modelos {candidate_models}: {last_error}")

    try:
        result = json.loads(response.text)
    except Exception:
        clean_text = response.text.strip()
        if clean_text.startswith("```json"):
            clean_text = clean_text[7:]
        if clean_text.endswith("```"):
            clean_text = clean_text[:-3]
        result = json.loads(clean_text)

    return result

def create_obsidian_note(
    analysis: dict,
    entry_type: str,
    attachment_rel_path: Optional[str] = None,
    attachment_bytes: Optional[bytes] = None,
    attachment_filename: Optional[str] = None,
    external_url: Optional[str] = None,
) -> Tuple[str, str, str]:
    """
    Retorna (file_path_ou_repo_path, title, folder_name)
    """
    now = datetime.now()
    date_str = now.strftime("%Y-%m-%d")
    time_str = now.strftime("%H:%M")
    timestamp_prefix = now.strftime("%Y%m%d_%H%M%S")

    title = analysis.get("title", f"Nota {date_str}")
    safe_title = sanitize_filename(title)
    filename = f"{date_str} - {safe_title}.md"

    # Escolhe a pasta de destino
    target_folder = analysis.get("folder", config.INBOX_SUBFOLDER)
    if target_folder not in VAULT_FOLDERS:
        target_folder = config.INBOX_SUBFOLDER

    tags = analysis.get("tags", [])
    yaml_tags = "\n".join([f"  - {t.replace('#', '')}" for t in tags])

    md_lines = [
        "---",
        f"title: \"{title}\"",
        f"date: {date_str} {time_str}",
        f"type: {entry_type}",
        f"folder: \"{target_folder}\"",
        "source: telegram",
        "tags:",
        yaml_tags,
        "---\n",
        f"# {title}\n",
    ]

    # Comentário do Usuário (se houver)
    user_note = analysis.get("user_note")
    if user_note:
        md_lines.append(f"> [!TIP] Minha Observação\n> {user_note}\n")

    # Link Externo (Instagram, Artigo, etc.)
    if external_url:
        md_lines.append(f"🔗 **Link Original:** {external_url}\n")

    # Anexo (Imagem ou Áudio)
    if attachment_rel_path:
        md_lines.append(f"> [!NOTE] Anexo Original\n> ![[{attachment_rel_path}]]\n")

    # Resumo
    summary = analysis.get("summary")
    if summary:
        md_lines.append("## 📌 Resumo")
        md_lines.append(summary)
        md_lines.append("")

    # Ações Acionáveis
    action_items = analysis.get("action_items", [])
    if action_items:
        md_lines.append("## ✅ Ações")
        for item in action_items:
            md_lines.append(f"- [ ] {item}")
        md_lines.append("")

    # Conteúdo Detalhado
    full_content = analysis.get("full_content")
    if full_content:
        md_lines.append("## 📝 Detalhes")
        md_lines.append(full_content)
        md_lines.append("")

    content = "\n".join(md_lines)
    content_bytes = content.encode("utf-8")

    # 1. Se estiver configurado para GitHub (Nuvem)
    if config.GITHUB_TOKEN:
        import github_service

        if attachment_bytes and attachment_filename:
            repo_attachment_path = f"{config.INBOX_SUBFOLDER}/attachments/{attachment_filename}"
            github_service.commit_file_to_github(
                file_path_in_repo=repo_attachment_path,
                content_bytes=attachment_bytes,
                commit_message=f"feat(attachment): add {attachment_filename} from telegram",
            )

        repo_note_path = f"{target_folder}/{filename}"
        github_service.commit_file_to_github(
            file_path_in_repo=repo_note_path,
            content_bytes=content_bytes,
            commit_message=f"feat({target_folder}): add '{title}' from telegram",
        )
        return repo_note_path, title, target_folder

    # 2. Modo Local (disco da máquina)
    dest_dir = config.OBSIDIAN_VAULT_PATH / target_folder
    dest_dir.mkdir(parents=True, exist_ok=True)
    file_path = dest_dir / filename

    if file_path.exists():
        filename = f"{date_str} - {safe_title} ({timestamp_prefix}).md"
        file_path = dest_dir / filename

    file_path.write_text(content, encoding="utf-8")
    return str(file_path), title, target_folder
