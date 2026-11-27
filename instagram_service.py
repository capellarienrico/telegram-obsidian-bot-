import re
import logging
from typing import Optional, Tuple
import httpx

logger = logging.getLogger(__name__)

INSTAGRAM_REGEX = re.compile(
    r'https?://(?:www\.)?instagram\.com/(?:p|reel|tv)/([a-zA-Z0-9_-]+)',
    re.IGNORECASE
)

def extract_instagram_url_and_comment(text: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Retorna (shortcode, clean_url, user_comment)
    """
    match = INSTAGRAM_REGEX.search(text)
    if not match:
        return None, None, None

    shortcode = match.group(1)
    clean_url = f"https://www.instagram.com/p/{shortcode}/"
    
    # Remove a URL do texto para sobrar o comentário do usuário
    user_comment = text.replace(match.group(0), "").strip()
    # Limpa parâmetros de query extras
    user_comment = re.sub(r'https?://\S+', '', user_comment).strip()
    
    return shortcode, clean_url, user_comment if user_comment else None

def fetch_instagram_post_data(shortcode: str) -> Tuple[Optional[str], Optional[bytes]]:
    """
    Busca a legenda e a imagem de thumbnail usando o embed público do Instagram.
    Não requer login nem cookies.
    """
    embed_url = f"https://www.instagram.com/p/{shortcode}/embed/captioned/"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    caption = None
    image_bytes = None

    try:
        with httpx.Client(timeout=10.0, follow_redirects=True) as client:
            resp = client.get(embed_url, headers=headers)
            if resp.status_code == 200:
                html = resp.text

                # Extrai a legenda
                cap_match = re.search(r'class="Caption"[^>]*>(.*?)</div>', html, re.DOTALL)
                if cap_match:
                    clean = re.sub(r'<[^>]+>', ' ', cap_match.group(1))
                    caption = " ".join(clean.split())
                    # Remove rodapé genérico de comentários do embed
                    caption = re.sub(r'View all \d+ comments.*', '', caption, flags=re.IGNORECASE).strip()

                # Extrai a imagem de capa (thumbnail)
                img_match = re.search(r'class="EmbeddedMediaImage"[^>]*src="([^"]+)"', html)
                if img_match:
                    img_url = img_match.group(1).replace("&amp;", "&")
                    try:
                        img_resp = client.get(img_url, headers=headers)
                        if img_resp.status_code == 200:
                            image_bytes = img_resp.content
                    except Exception as e:
                        logger.warning(f"Erro ao baixar thumbnail do Instagram: {e}")

    except Exception as e:
        logger.error(f"Erro ao buscar embed do Instagram ({shortcode}): {e}")

    return caption, image_bytes
