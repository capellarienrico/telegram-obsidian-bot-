import base64
import logging
from typing import Optional
import httpx

import config

logger = logging.getLogger(__name__)

class GitHubSyncError(Exception):
    pass

def commit_file_to_github(
    file_path_in_repo: str,
    content_bytes: bytes,
    commit_message: str,
) -> dict:
    """
    Cria ou atualiza um arquivo diretamente no repositório do GitHub via REST API.
    Não requer git instalado no container/servidor.
    """
    if not config.GITHUB_TOKEN or not config.GITHUB_REPO:
        raise GitHubSyncError("GITHUB_TOKEN ou GITHUB_REPO não configurados.")

    url = f"https://api.github.com/repos/{config.GITHUB_REPO}/contents/{file_path_in_repo}"
    headers = {
        "Authorization": f"Bearer {config.GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    # Verifica se o arquivo já existe no repositório para obter o sha
    sha: Optional[str] = None
    with httpx.Client(timeout=15.0) as client:
        check_resp = client.get(url, headers=headers)
        if check_resp.status_code == 200:
            sha = check_resp.json().get("sha")

        b64_content = base64.b64encode(content_bytes).decode("utf-8")
        payload = {
            "message": commit_message,
            "content": b64_content,
            "branch": config.GITHUB_BRANCH,
        }
        if sha:
            payload["sha"] = sha

        put_resp = client.put(url, headers=headers, json=payload)
        if put_resp.status_code not in (200, 201):
            logger.error(f"Erro ao commitar no GitHub: {put_resp.status_code} - {put_resp.text}")
            raise GitHubSyncError(f"GitHub API Error {put_resp.status_code}: {put_resp.text}")

        return put_resp.json()
