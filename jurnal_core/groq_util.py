"""Pembantu pemanggilan Groq (tanpa ketergantungan Streamlit)."""
import json
import re
import time


def daftar_model_groq(api_key):
    from groq import Groq

    ids = [m.id for m in Groq(api_key=api_key).models.list().data]
    skip = ("whisper", "tts", "guard", "embed", "orpheus", "playai", "safeguard", "compound")
    return sorted(i for i in ids if not any(k in i.lower() for k in skip))


def terjemah_kata_kunci(api_key, model, teks):
    """Ubah kata kunci (mis. bahasa Indonesia) jadi kata kunci Inggris untuk pencarian jurnal."""
    from groq import Groq

    try:
        r = Groq(api_key=api_key).chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": (
                "Terjemahkan kata kunci pencarian berikut ke bahasa Inggris akademik secara setia. "
                "Jangan menambah kata atau konsep baru, jangan diganti dengan istilah yang lebih umum, "
                "maksimal 5 kata. Jika sudah bahasa Inggris, kembalikan apa adanya. "
                "Jawab hanya kata kuncinya, tanpa tanda kutip atau penjelasan.\n\nKata kunci: " + teks)}],
            max_tokens=40,
            temperature=0,
        )
        out = r.choices[0].message.content.strip().splitlines()[0].strip(" \"'")
        return out if 2 <= len(out) <= 120 else teks
    except Exception:
        return teks


def _lama_tunggu(pesan):
    """Baca 'Please try again in 33.01s' dari pesan 429; kembalikan detik (atau None)."""
    m = re.search(r"try again in\s+(?:(\d+)m)?\s*([\d.]+)(ms|s)", pesan)
    if not m:
        return 8
    detik = float(m.group(2)) / (1000 if m.group(3) == "ms" else 1) + 60 * int(m.group(1) or 0)
    return detik + 1


def _minta_json(client, model, prompt, pakai_json, ekstra, suhu=0.2, maks=None):
    kw = {}
    if pakai_json:
        kw["response_format"] = {"type": "json_object"}
    if ekstra:  # model "reasoning" jangan menghabiskan token untuk berpikir
        nm = model.lower()
        if "gpt-oss" in nm:
            kw["reasoning_effort"] = "low"
        elif "qwen3" in nm:
            kw["reasoning_effort"] = "none"
    r = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=maks or (3500 if any(k in model.lower() for k in ("gpt-oss", "qwen3", "r1", "deepseek")) else 1500),
        temperature=suhu,
        **kw,
    )
    return r.choices[0].message.content or ""


ALIAS = {
    "inti": ["inti"],
    "tujuan": ["tujuan"],
    "gap": ["gap", "permasalahan", "masalah"],
    "metode": ["metode"],
    "kesimpulan": ["kesimpulan"],
}


KOSONG = "Tidak dijelaskan secara rinci dalam abstrak."


def _datar(nilai):
    if isinstance(nilai, dict):
        return " ".join(_datar(v) for v in nilai.values()).strip()
    if isinstance(nilai, list):
        return " ".join(_datar(v) for v in nilai).strip()
    return str(nilai or "").strip()


def _kumpul(obj, hasil):
    """Cari isi tiap bagian di mana pun dalam JSON; nama kunci tidak harus persis."""
    if isinstance(obj, list):
        for x in obj:
            _kumpul(x, hasil)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            nk = re.sub(r"[^a-z]", "", str(k).lower())
            cocok = next((kk for kk, al in ALIAS.items() if any(a in nk for a in al)), None)
            if cocok:
                teks = _datar(v)
                if cocok not in hasil and len(teks) >= 8:
                    hasil[cocok] = teks
            elif isinstance(v, (dict, list)):
                _kumpul(v, hasil)


def urutkan_model(pilihan):
    """Pilih model utama dan cadangan dari daftar model Groq (model biasa lebih disukai daripada model penalaran)."""
    if not pilihan:
        return "", ""
    nalar = ("r1", "gpt-oss", "qwen3", "deepseek", "reason", "kimi", "allam")
    biasa = [p for p in pilihan if not any(k in p.lower() for k in nalar)] or pilihan
    urutan = (
        [p for p in biasa if "llama-3.3-70b" in p]
        + [p for p in biasa if "llama-3.1-8b-instant" in p]
        + [p for p in biasa if "llama-4" in p]
        + biasa
    )
    model = urutan[0]
    lain = [p for p in urutan if p != model]
    return model, (lain[0] if lain else model)
