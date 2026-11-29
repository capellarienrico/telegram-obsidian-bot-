import logging
import asyncio
import traceback
from datetime import datetime
from pathlib import Path
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

import config
import processor
import instagram_service

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

def is_user_allowed(user_id: int) -> bool:
    if not config.ALLOWED_TELEGRAM_USER_IDS:
        return False
    return user_id in config.ALLOWED_TELEGRAM_USER_IDS

def format_error_detail(exc: Exception) -> str:
    """Inclui arquivo e linha do último frame do traceback para facilitar diagnóstico."""
    tb = traceback.extract_tb(exc.__traceback__)
    if tb:
        last = tb[-1]
        filename = Path(last.filename).name
        return f"{exc} ({filename}:{last.lineno} em {last.name})"
    return str(exc)

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not is_user_allowed(user.id):
        await update.message.reply_text(
            f"🔒 Acesso restrito!\nSeu User ID: `{user.id}`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    await update.message.reply_text(
        f"👋 Olá, {user.first_name}!\n\n"
        f"🧠 **Seu Assistente de Segundo Cérebro está pronto.**\n\n"
        f"O que você pode me enviar:\n"
        f"• 📸 **Links do Instagram:** Extraio a receita, loja, dica e seus comentários e salvo na pasta certa!\n"
        f"• 🎙️ **Áudios de voz:** Transcrevo e crio tarefas `- [ ]`.\n"
        f"• 🖼️ **Prints e Fotos:** Faço OCR e anexo a imagem.\n"
        f"• 💬 **Textos e Tarefas:** Organizo com tags e frontmatter.\n\n"
        f"💡 *Dica:* Você pode adicionar comentários junto de qualquer link ou foto!",
        parse_mode=ParseMode.MARKDOWN,
    )

async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not is_user_allowed(user.id):
        return

    mode = f"🌐 GitHub (`{config.GITHUB_REPO}`)" if config.GITHUB_TOKEN else f"💻 Local (`{config.OBSIDIAN_VAULT_PATH}`)"
    status_text = (
        f"⚙️ **Status do Sistema**:\n\n"
        f"• **Modo de Sincronização:** {mode}\n"
        f"• **Modelo Gemini:** `{config.GEMINI_MODEL}`\n"
        f"• **Seu User ID:** `{user.id}`"
    )
    await update.message.reply_text(status_text, parse_mode=ParseMode.MARKDOWN)

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    user = update.effective_user
    if not is_user_allowed(user.id):
        await update.message.reply_text(f"🔒 Não autorizado. Seu ID: `{user.id}`", parse_mode=ParseMode.MARKDOWN)
        return

    user_text = update.message.text
    if not user_text:
        return

    # 1. Verifica se contém link do Instagram
    shortcode, ig_url, user_comment = instagram_service.extract_instagram_url_and_comment(user_text)

    if shortcode:
        status_msg = await update.message.reply_text("📸 Extraindo conteúdo do Instagram...")
        try:
            caption, img_bytes = await asyncio.to_thread(instagram_service.fetch_instagram_post_data, shortcode)

            prompt = f"Link do Instagram: {ig_url}\n"
            if caption:
                prompt += f"Legenda original do post: {caption}\n"
            if user_comment:
                prompt += f"Comentário/Instrução do Usuário: {user_comment}\n"

            analysis = await asyncio.to_thread(
                processor.process_with_gemini,
                content_type="post do Instagram",
                text_prompt=prompt,
                media_bytes=img_bytes,
                mime_type="image/jpeg" if img_bytes else None,
            )

            attachment_filename = f"ig_{shortcode}.jpg" if img_bytes else None
            rel_attachment = f"{config.INBOX_SUBFOLDER}/attachments/{attachment_filename}" if img_bytes else None

            file_path, title, folder = await asyncio.to_thread(
                processor.create_obsidian_note,
                analysis=analysis,
                entry_type="instagram",
                attachment_rel_path=rel_attachment,
                attachment_bytes=img_bytes,
                attachment_filename=attachment_filename,
                external_url=ig_url,
            )

            reply = (
                f"✅ **Post do Instagram catalogado!**\n\n"
                f"📌 **Título:** {title}\n"
                f"📁 **Pasta:** `{folder}`\n"
                f"🏷️ **Tags:** {', '.join(analysis.get('tags', []))}"
            )
            if user_comment:
                reply += f"\n💬 *Sua anotação foi destacada na nota!*"
            if analysis.get("action_items"):
                reply += f"\n⚡ **Ações extraídas:** {len(analysis['action_items'])} tarefas"

            await status_msg.edit_text(reply, parse_mode=ParseMode.MARKDOWN)
            return

        except Exception as e:
            logger.exception("Erro ao processar Instagram:")
            await status_msg.edit_text(f"❌ Erro ao processar post do Instagram: {format_error_detail(e)}")
            return

    # 2. Mensagem de texto normal
    status_msg = await update.message.reply_text("🧠 Processando sua nota...")

    try:
        analysis = await asyncio.to_thread(
            processor.process_with_gemini,
            content_type="mensagem de texto / ideia",
            text_prompt=user_text,
        )
        file_path, title, folder = await asyncio.to_thread(
            processor.create_obsidian_note,
            analysis=analysis,
            entry_type="text",
        )

        reply = (
            f"✅ **Nota salva no Obsidian!**\n\n"
            f"📌 **Título:** {title}\n"
            f"📁 **Pasta:** `{folder}`\n"
            f"🏷️ **Tags:** {', '.join(analysis.get('tags', []))}"
        )
        if analysis.get("action_items"):
            reply += f"\n\n⚡ **Ações extraídas:** {len(analysis['action_items'])} tarefas"

        await status_msg.edit_text(reply, parse_mode=ParseMode.MARKDOWN)

    except Exception as e:
        logger.exception("Erro ao processar texto:")
        await status_msg.edit_text(f"❌ Erro ao criar nota: {format_error_detail(e)}")

async def handle_voice_or_audio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not is_user_allowed(user.id):
        await update.message.reply_text(f"🔒 Não autorizado. Seu ID: `{user.id}`", parse_mode=ParseMode.MARKDOWN)
        return

    voice = update.message.voice or update.message.audio
    if not voice:
        return

    caption = update.message.caption or ""
    status_msg = await update.message.reply_text("🎙️ Processando áudio com Gemini...")

    try:
        file = await context.bot.get_file(voice.file_id)
        audio_bytes = await file.download_as_bytearray()

        now_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        ext = "ogg" if update.message.voice else (voice.file_name.split(".")[-1] if voice.file_name else "mp3")
        attachment_filename = f"audio_{now_str}.{ext}"
        
        # Salva localmente se estiver em modo local
        if not config.GITHUB_TOKEN:
            attachment_path = config.get_attachments_path() / attachment_filename
            attachment_path.write_bytes(audio_bytes)

        mime_type = "audio/ogg" if update.message.voice else (voice.mime_type or "audio/mp3")

        prompt = "Transcreva detalhadamente o áudio, identifique insights, tarefas e contexto."
        if caption:
            prompt += f"\nComentário/Instrução adicional do usuário: {caption}"

        analysis = await asyncio.to_thread(
            processor.process_with_gemini,
            content_type="áudio / mensagem de voz falada",
            text_prompt=prompt,
            media_bytes=bytes(audio_bytes),
            mime_type=mime_type,
        )

        rel_attachment = f"{config.INBOX_SUBFOLDER}/attachments/{attachment_filename}"
        file_path, title, folder = await asyncio.to_thread(
            processor.create_obsidian_note,
            analysis=analysis,
            entry_type="audio",
            attachment_rel_path=rel_attachment,
            attachment_bytes=bytes(audio_bytes),
            attachment_filename=attachment_filename,
        )

        reply = (
            f"🎙️ **Áudio transcrito e salvo!**\n\n"
            f"📌 **Título:** {title}\n"
            f"📁 **Pasta:** `{folder}`\n"
            f"🏷️ **Tags:** {', '.join(analysis.get('tags', []))}"
        )
        if analysis.get("action_items"):
            reply += f"\n\n⚡ **Ações extraídas:** {len(analysis['action_items'])} tarefas"

        await status_msg.edit_text(reply, parse_mode=ParseMode.MARKDOWN)

    except Exception as e:
        logger.exception("Erro ao processar áudio:")
        await status_msg.edit_text(f"❌ Erro ao processar áudio: {format_error_detail(e)}")

async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not is_user_allowed(user.id):
        await update.message.reply_text(f"🔒 Não autorizado. Seu ID: `{user.id}`", parse_mode=ParseMode.MARKDOWN)
        return

    photos = update.message.photo
    if not photos:
        return

    best_photo = photos[-1]
    caption = update.message.caption or ""

    status_msg = await update.message.reply_text("🖼️ Analisando imagem e extraindo texto...")

    try:
        file = await context.bot.get_file(best_photo.file_id)
        photo_bytes = await file.download_as_bytearray()

        now_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        attachment_filename = f"img_{now_str}.jpg"

        if not config.GITHUB_TOKEN:
            attachment_path = config.get_attachments_path() / attachment_filename
            attachment_path.write_bytes(photo_bytes)

        prompt = "Analise a imagem, extraia todo o texto importante (OCR) e faça um resumo estruturado."
        if caption:
            prompt += f"\nComentário do Usuário: {caption}\n(Dê prioridade máxima a este comentário!)"

        analysis = await asyncio.to_thread(
            processor.process_with_gemini,
            content_type="imagem / printscreen / foto",
            text_prompt=prompt,
            media_bytes=bytes(photo_bytes),
            mime_type="image/jpeg",
        )

        rel_attachment = f"{config.INBOX_SUBFOLDER}/attachments/{attachment_filename}"
        file_path, title, folder = await asyncio.to_thread(
            processor.create_obsidian_note,
            analysis=analysis,
            entry_type="image",
            attachment_rel_path=rel_attachment,
            attachment_bytes=bytes(photo_bytes),
            attachment_filename=attachment_filename,
        )

        reply = (
            f"🖼️ **Imagem catalogada e salva!**\n\n"
            f"📌 **Título:** {title}\n"
            f"📁 **Pasta:** `{folder}`\n"
            f"🏷️ **Tags:** {', '.join(analysis.get('tags', []))}"
        )
        if caption:
            reply += f"\n💬 *Sua anotação foi destacada na nota!*"

        await status_msg.edit_text(reply, parse_mode=ParseMode.MARKDOWN)

    except Exception as e:
        logger.exception("Erro ao processar imagem:")
        await status_msg.edit_text(f"❌ Erro ao processar imagem: {format_error_detail(e)}")

def main():
    if not config.TELEGRAM_BOT_TOKEN:
        print("❌ ERRO: TELEGRAM_BOT_TOKEN não está definido no arquivo .env!")
        return

    app = ApplicationBuilder().token(config.TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("status", status_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, handle_voice_or_audio))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))

    print("🚀 Bot iniciado com suporte a Instagram, Comentários e Organização de Pastas!")
    app.run_polling()

if __name__ == "__main__":
    main()
