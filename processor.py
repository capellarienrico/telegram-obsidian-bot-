import re
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

import config

def sanitize_filename(title: str, max_len: int = 50) -> str:
    """Remove caracteres inválidos para nomes de arquivos no Windows."""
    clean = re.sub(r'[\\/*?:"<>|]', "", title)
    clean = clean.strip().replace("\n", " ").replace("\r", "")
    clean = re.sub(r"\s+", " ", clean)
    if not clean:
        clean = "Nota Sem Titulo"
    return clean[:max_len].strip()

SYSTEM_PROMPT = """Você é um assistente pessoal de Segundo Cérebro (Second Brain) integrado ao Obsidian.
Sua função é receber entradas (texto, transcrição de áudio, ou descrição de imagem) e transformá-las em uma nota estruturada para o Obsidian.

Responda SEMPRE em formato JSON com a seguinte estrutura:
{
  "title": "Título conciso e claro para a nota (máximo 6 palavras, sem pontuações proibidas em arquivos)",
  "category": "ideia | tarefa | reuniao | referencia | pessoal | estudo",
  "tags": ["tag1", "tag2"],
  "summary": "Resumo objetivo em tópicos com os pontos principais",
  "action_items": [
    "Item de ação 1 (se houver)",
    "Item de ação 2"
  ],
  "full_content": "Transcrição formatada, raciocínio detalhado ou texto original organizado com clareza em Markdown"
}
"""

def get_gemini_client():
    if not config.GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY não foi configurada no arquivo .env!")

    try:
        from google import genai
        return genai.Client(api_key=config.GEMINI_API_KEY)
    except ImportError:
        raise ImportError(
            "O pacote 'google-genai' não está instalado. "
            "Execute: pip install google-genai"
        )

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
        prompt += f"Texto/Instrução adicional: {text_prompt}\n"
    prompt += "\nEstruture as informações seguindo o formato JSON especificado nas instruções do sistema."
    
    contents.append(prompt)

    # Lista de modelos para fallback caso um esteja congestionado (503)
    candidate_models = [config.GEMINI_MODEL, "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    # Remove duplicados preservando ordem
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
) -> Tuple[str, str]:
    now = datetime.now()
    date_str = now.strftime("%Y-%m-%d")
    time_str = now.strftime("%H:%M")
    timestamp_prefix = now.strftime("%Y%m%d_%H%M%S")

    title = analysis.get("title", f"Nota {date_str}")
    safe_title = sanitize_filename(title)
    filename = f"{date_str} - {safe_title}.md"

    category = analysis.get("category", "inbox")
    tags = analysis.get("tags", [])
    if category not in tags:
        tags.insert(0, category)

    yaml_tags = "\n".join([f"  - {t.replace('#', '')}" for t in tags])

    # Monta o corpo da nota Markdown
    md_lines = [
        "---",
        f"title: \"{title}\"",
        f"date: {date_str} {time_str}",
        f"type: {entry_type}",
        "source: telegram",
        "tags:",
        yaml_tags,
        "---\n",
        f"# {title}\n",
    ]

    if attachment_rel_path:
        md_lines.append(f"> [!NOTE] Anexo Original\n> ![[{attachment_rel_path}]]\n")

    summary = analysis.get("summary")
    if summary:
        md_lines.append("## 📌 Resumo")
        md_lines.append(summary)
        md_lines.append("")

    action_items = analysis.get("action_items", [])
    if action_items:
        md_lines.append("## ✅ Ações")
        for item in action_items:
            md_lines.append(f"- [ ] {item}")
        md_lines.append("")

    full_content = analysis.get("full_content")
    if full_content:
        md_lines.append("## 📝 Conteúdo Detalhado")
        md_lines.append(full_content)
        md_lines.append("")

    content = "\n".join(md_lines)
    content_bytes = content.encode("utf-8")

    # 1. Se estiver configurado para GitHub (Nuvem ou Sync Remoto)
    if config.GITHUB_TOKEN:
        import github_service

        # Se houver anexo, commita primeiro o anexo
        if attachment_bytes and attachment_filename:
            repo_attachment_path = f"{config.INBOX_SUBFOLDER}/attachments/{attachment_filename}"
            github_service.commit_file_to_github(
                file_path_in_repo=repo_attachment_path,
                content_bytes=attachment_bytes,
                commit_message=f"feat(attachment): add {attachment_filename} from telegram",
            )

        repo_note_path = f"{config.INBOX_SUBFOLDER}/{filename}"
        github_service.commit_file_to_github(
            file_path_in_repo=repo_note_path,
            content_bytes=content_bytes,
            commit_message=f"feat(inbox): add note '{title}' from telegram",
        )
        return repo_note_path, title

    # 2. Modo Local (disco da máquina)
    inbox = config.get_inbox_path()
    file_path = inbox / filename

    if file_path.exists():
        filename = f"{date_str} - {safe_title} ({timestamp_prefix}).md"
        file_path = inbox / filename

    file_path.write_text(content, encoding="utf-8")
    return str(file_path), title
