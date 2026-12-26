from pathlib import Path
import shutil

files = [
    Path("frontend/index.html"),
    Path("frontend/app.js"),
]

for path in files:
    backup = path.with_suffix(path.suffix + ".bak")
    if not backup.exists():
        shutil.copy2(path, backup)

    content = path.read_text(encoding="utf-8")

    content = content.replace("\u0393\u00e9\u2563", "\u20b9")
    content = content.replace("\u0393\u00c7\u00f6", "\u2014")

    if path.name == "app.js":
        content = content.replace(
            "paragraph.textContent = text;",
            r'paragraph.textContent = text.replace(/\\\*/g, "*").replace(/\*\*/g, "");'
        )

    path.write_text(content, encoding="utf-8")
    print("Updated:", path)

print("Display fix completed.")