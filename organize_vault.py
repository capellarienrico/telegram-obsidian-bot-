import os
import shutil
import re
from pathlib import Path

SOURCE = Path(r"C:\Users\User\Downloads\obs_extracted\Main vault")
DEST = Path(r"C:\Users\User\Documents\Obsidian Vault")

# Definição de pastas de destino
CATEGORY_FOLDERS = {
    "Perfumes MOC": "Perfumes",
    "Books MOC": "Livros & Leituras",
    "Artigos MOC": "Artigos & Leituras",
    "Mental Health MOC": "Saúde Mental & Bem-estar",
    "Shop MOC": "Compras & Brechós",
    "Work MOC": "Trabalho & Carreira",
    "Recipes MOC": "Gastronomia & Receitas",
    "Food MOC": "Gastronomia & Receitas",
    "Movies MOC": "Cinema & Séries",
    "TV MOC": "Cinema & Séries",
    "Media MOC": "Cinema & Séries",
    "IA MOC": "IA & Tecnologia",
    "Study MOC": "Estudos & Referências",
    "Games MOC": "Jogos & Lazer",
    "Music MOC": "Música",
    "Finance MOC": "Finanças",
    "Home MOC": "Casa & Organização",
    "Travel MOC": "Viagens",
}

# Cria pastas base
for folder_name in set(CATEGORY_FOLDERS.values()):
    (DEST / folder_name).mkdir(parents=True, exist_ok=True)

(DEST / "01 - Daily Notes").mkdir(parents=True, exist_ok=True)
(DEST / "02 - MOCs").mkdir(parents=True, exist_ok=True)

# 1. Copia Daily Notes
daily_source = SOURCE / "Daily notes"
if daily_source.exists():
    for f in daily_source.glob("*.md"):
        shutil.copy2(f, DEST / "01 - Daily Notes" / f.name)
print("✅ Daily notes copiadas.")

# 2. Mapeamento de notas para categorias
all_notes = list(SOURCE.glob("*.md"))
classified = {}
unclassified = []

for n in all_notes:
    if n.name.endswith("MOC.md"):
        continue

    content = n.read_text(encoding="utf-8", errors="ignore")
    mocs = re.findall(r"\[\[(.*?)\]\]", content)
    mocs = [m for m in mocs if "MOC" in m]

    # Regras manuais para notas sem MOC
    if "obsidian at work" in n.name.lower():
        target_cat = "Trabalho & Carreira"
        target_moc = "Work MOC"
    elif "mercado" in n.name.lower():
        target_cat = "Compras & Brechós"
        target_moc = "Shop MOC"
    elif mocs:
        primary_moc = mocs[0]
        target_cat = CATEGORY_FOLDERS.get(primary_moc, "Outros")
        target_moc = primary_moc
    else:
        target_cat = "Outros"
        target_moc = None

    classified[n.name] = {
        "source_path": n,
        "category": target_cat,
        "moc": target_moc,
        "content": content,
    }

# 3. Copia cada nota para a pasta correspondente
for note_name, info in classified.items():
    dest_folder = DEST / info["category"]
    dest_folder.mkdir(parents=True, exist_ok=True)
    dest_file = dest_folder / note_name
    shutil.copy2(info["source_path"], dest_file)

print(f"✅ {len(classified)} notas organizadas em suas respectivas pastas.")

# 4. Gera MOCs estruturados com links ricos
moc_groups = {}
for note_name, info in classified.items():
    if info["moc"]:
        moc_groups.setdefault(info["moc"], []).append((note_name, info["content"]))

# Criação de índices para cada MOC
for moc_name in CATEGORY_FOLDERS.keys():
    clean_moc_name = moc_name if moc_name.endswith(".md") else f"{moc_name}.md"
    moc_file = DEST / "02 - MOCs" / clean_moc_name

    items = moc_groups.get(moc_name, [])
    # Ordena alfabeticamente
    items.sort(key=lambda x: x[0])

    lines = [
        "---",
        f"title: \"{clean_moc_name.replace('.md', '')}\"",
        "type: moc",
        "tags:",
        f"  - moc",
        f"  - index",
        "---",
        f"# 🗺️ {clean_moc_name.replace('.md', '')}\n",
        f"> Mapa de Conteúdo e Índice Central ({len(items)} notas relacionadas)\n",
        "## 📑 Notas Catalogadas\n",
    ]

    if not items:
        lines.append("_Nenhuma nota catalogada ainda neste índice._\n")
    else:
        # Se for Perfumes, agrupa por perfil ou marca
        if "Perfumes" in moc_name:
            lines.append("| Perfume | Marca / Perfil | Ocasião / Família |")
            lines.append("| :--- | :--- | :--- |")
            for filename, content in items:
                title = filename.replace(".md", "")
                marca_match = re.search(r"\*\*Marca:\*\*\s*(.*)", content)
                marca = marca_match.group(1).strip() if marca_match else "-"
                familia_match = re.search(r"\*\*(Família|Perfil):\*\*\s*(.*)", content)
                familia = familia_match.group(2).strip() if familia_match else "-"
                lines.append(f"| [[{title}]] | {marca} | {familia} |")
        else:
            for filename, content in items:
                title = filename.replace(".md", "")
                lines.append(f"- [[{title}]]")

    lines.append("\n---\n*Gerado automaticamente pelo Antigravity Second Brain Organizer.*")
    moc_file.write_text("\n".join(lines), encoding="utf-8")

print(f"✅ Todos os MOCs preenchidos e salvos em '02 - MOCs'.")
