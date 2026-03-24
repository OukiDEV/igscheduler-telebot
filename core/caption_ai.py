"""
AI Caption Generator - menggunakan Groq (gratis)
Model: llama-3.3-70b-versatile
"""
import os
import json
import aiohttp
from loguru import logger


GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "llama-3.3-70b-versatile"

HASHTAG_PRESETS = {
    "viral": "#viral #fyp #trending #foryou #foryoupage",
    "motivasi": "#motivasi #quotes #inspire #semangatpagi #sukses",
    "hiburan": "#hiburan #lucu #ngakak #funny #meme",
    "edukasi": "#edukasi #belajar #tips #infomenarik #faktaunik",
    "lifestyle": "#lifestyle #kehidupan #daily #vlog #keseharian",
}


async def generate_caption(
    title: str = None,
    original_caption: str = None,
    category: str = "viral",
    variations: int = 3,
    language: str = "id",
) -> list[dict]:
    """
    Generate caption AI dari judul atau caption asli pakai Groq.

    Returns list of dicts:
    [{"caption": "...", "hashtags": "..."}, ...]
    """
    if not GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY belum diset di .env")

    context_parts = []
    if title:
        context_parts.append(f"Judul video: {title}")
    if original_caption:
        context_parts.append(f"Caption asli: {original_caption}")

    if not context_parts:
        raise ValueError("Harus ada minimal title atau original_caption")

    context = "\n".join(context_parts)
    lang_instruction = "Bahasa Indonesia yang natural dan casual (gaul, singkat, relatable)" if language == "id" else "Natural casual English"

    prompt = f"""Kamu adalah copywriter media sosial yang ahli bikin caption Instagram yang engaging dan viral.

Konteks konten:
{context}

Tugas:
- Buat tepat {variations} variasi caption Instagram yang BERBEDA satu sama lain
- Gaya bahasa: {lang_instruction}
- Tiap caption: 1-3 kalimat, singkat dan catchy
- Boleh pakai emoji yang relevan
- JANGAN copy paste teks di atas, harus original tapi relevan
- Kategori konten: {category}

Balas HANYA dengan JSON array, tanpa teks lain apapun sebelum atau sesudah JSON:
[
  {{
    "caption": "teks caption di sini",
    "hashtags": "#hashtag1 #hashtag2 #hashtag3 #hashtag4 #hashtag5"
  }}
]

PENTING: Array harus berisi tepat {variations} objek."""

    try:
        headers = {
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": GROQ_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 1000,
            "temperature": 0.8,
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(GROQ_API_URL, headers=headers, json=payload) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    raise Exception(f"Groq API error {resp.status}: {error_text}")
                data = await resp.json()

        raw = data["choices"][0]["message"]["content"].strip()

        # Bersihkan markdown fence kalau ada
        if "```" in raw:
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        raw = raw.strip()

        results = json.loads(raw)

        # Pastikan format benar & tambah hashtag preset kalau kurang
        preset = HASHTAG_PRESETS.get(category, "")
        cleaned = []
        for item in results:
            caption = item.get("caption", "").strip()
            hashtags = item.get("hashtags", "").strip()
            if preset and len(hashtags.split()) < 5:
                hashtags = f"{hashtags} {preset}".strip()
            cleaned.append({"caption": caption, "hashtags": hashtags})

        # Pastikan jumlah variasi sesuai
        while len(cleaned) < variations:
            cleaned.append(cleaned[0] if cleaned else {"caption": title or "Check this out!", "hashtags": preset})

        return cleaned[:variations]

    except json.JSONDecodeError as e:
        logger.error(f"Gagal parse JSON dari Groq: {e}\nRaw: {raw}")
        fallback_caption = original_caption or title or "Check this out!"
        return [{"caption": fallback_caption, "hashtags": HASHTAG_PRESETS.get(category, "")}] * variations

    except Exception as e:
        logger.error(f"Error generate_caption: {e}")
        raise


async def rewrite_caption_variants(original_caption: str, count: int = 3) -> list[dict]:
    """Shortcut: buat N variasi dari 1 caption asli"""
    return await generate_caption(original_caption=original_caption, variations=count)