# Telegram ➔ Obsidian Harness 🧠

Harness inteligente em segundo plano que recebe suas mensagens de texto, áudios e fotos/prints no Telegram, processa com o **Google Gemini** (transcrição, OCR, raciocínio e categorização) e salva notas estruturadas diretamente no seu **Vault do Obsidian**.

---

## 🚀 Como Configurar em 3 Passos

### 1. Criar o Bot no Telegram
1. Abra o Telegram e converse com o [@BotFather](https://t.me/BotFather).
2. Envie o comando `/newbot` e siga as instruções para escolher nome e username.
3. Guarde o **Token HTTP API** fornecido.

### 2. Descobrir seu Telegram ID (Segurança)
1. Converse com o [@userinfobot](https://t.me/userinfobot) no Telegram.
2. Ele responderá com o seu `Id` numérico (ex: `123456789`).
3. *(Isso garante que apenas você possa interagir com o bot e gastar seus tokens).*

### 3. Configurar o `.env`
Crie um arquivo `.env` dentro desta pasta (`C:\Users\User\telegram-obsidian-bot\.env`) baseado no `.env.example`:

```env
TELEGRAM_BOT_TOKEN=seu_token_do_botfather
ALLOWED_TELEGRAM_USER_IDS=seu_id_numerico
GEMINI_API_KEY=sua_gemini_api_key
OBSIDIAN_VAULT_PATH=C:\Users\User\Documents\Obsidian Vault
INBOX_SUBFOLDER=00 - Inbox
GEMINI_MODEL=gemini-2.5-flash
```

---

## 📦 Instalação e Execução

No terminal, dentro da pasta `C:\Users\User\telegram-obsidian-bot`:

```powershell
# 1. Instalar dependências
pip install -r requirements.txt

# 2. Iniciar o bot
python bot.py
```

---

## ✨ O que ele faz:
* 🎙️ **Áudios de voz:** Transcreve na íntegra, detecta pontos chave e extrai tarefas pendentes com checkboxes `- [ ]`. Salva o áudio na pasta de anexos do Obsidian e linka na nota.
* 📸 **Prints e Fotos:** Faz OCR completo, resume o conteúdo e anexa a imagem à nota.
* 💬 **Textos e Links:** Formata ideias soltas, categoriza e insere tags adequadas no Frontmatter YAML.
