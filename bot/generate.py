#!/usr/bin/env python3
"""Membuat konten harian: satu jurnal "Bermanfaat", ringkasan untuk orang awam, dan dua slide carousel.

Jalankan dari root repo:  python -m bot.generate
Hasil: images/<tanggal>/slide_XX.jpg dan out/content.json.
Jika konten hari ini sudah pernah dibuat, konten yang sama dipakai lagi (tidak berganti topik).
"""
import datetime
import io
import json
import os
import pathlib
import random
import re
import shutil
import sys

from PIL import Image

from jurnal_core.gambar import render_kartu
from jurnal_core.groq_util import daftar_model_groq, urutkan_model
from jurnal_core.kartu_ai import buat_kartu_raw
from jurnal_core.pencarian import cari_jurnal
from jurnal_core.topik import TOPIK_BERMANFAAT

ROOT = pathlib.Path(__file__).resolve().parent.parent
HISTORY = ROOT / "data" / "riwayat_bot.json"
IMAGES = ROOT / "images"
OUT = ROOT / "out" / "content.json"
HANDLE = os.environ.get("HANDLE") or "@datajasaa"
SIMPAN_HARI = 14  # folder gambar yang lebih tua dihapus
MIN_ABSTRAK = 300  # abstrak yang lebih pendek tidak cukup untuk dijadikan kartu

# topik Threads (satu kata) dan hashtag Instagram untuk tiap topik
TAG_TOPIK = {
    "Kesehatan & Gaya Hidup": ("Kesehatan", ["#kesehatan", "#gayahidupsehat", "#hidupsehat"]),
    "Kesehatan Mental": ("Psikologi", ["#kesehatanmental", "#mentalhealth", "#psikologi"]),
    "Tidur & Istirahat": ("Tidur", ["#tidur", "#istirahat", "#polatidur"]),
    "Olahraga & Kebugaran": ("Olahraga", ["#olahraga", "#kebugaran", "#hidupsehat"]),
    "Gizi & Pola Makan": ("Nutrisi", ["#gizi", "#polamakan", "#nutrisi"]),
    "Ide Bisnis & Kewirausahaan": ("Bisnis", ["#bisnis", "#kewirausahaan", "#ideabisnis"]),
    "Bisnis Digital & E-commerce": ("Ecommerce", ["#bisnisdigital", "#ecommerce", "#onlineshop"]),
    "Teknologi": ("Teknologi", ["#teknologi", "#inovasi", "#digital"]),
    "Kecerdasan Buatan (AI)": ("AI", ["#ai", "#kecerdasanbuatan", "#teknologi"]),
    "Keuangan Pribadi": ("Keuangan", ["#keuangan", "#finansial", "#atoruang"]),
    "Produktivitas & Kebiasaan": ("Produktivitas", ["#produktivitas", "#kebiasaan", "#fokus"]),
    "Belajar & Pendidikan": ("Belajar", ["#belajar", "#pendidikan", "#tipsbelajar"]),
    "Psikologi & Hubungan Sosial": ("Psikologi", ["#psikologi", "#hubungan", "#sosial"]),
    "Lingkungan & Energi": ("Lingkungan", ["#lingkungan", "#energi", "#berkelanjutan"]),
}
HASHTAG_UMUM = ["#jurnal", "#penelitian", "#sains"]

DEMO_ITEM = {
    "id": "https://doi.org/10.0000/demo",
    "judul": "Sleep duration and memory performance in adults",
    "tahun": 2023,
    "penulis": "A. Penulis, B. Penulis",
    "sumber": "Journal of Sleep Research",
    "link": "https://doi.org/10.0000/demo",
    "teks": "x" * 400,
}
DEMO_KARTU = {
    "judul": "Gua mulai tidur 8 jam biar ingatan lebih tajam setelah baca jurnal ini.",
    "isi": "Penelitian ini menemukan orang yang tidur cukup punya [[ingatan lebih baik]] daripada yang kurang tidur.",
}


def hari_ini():
    """Tanggal menurut WIB (server GitHub memakai UTC)."""
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7))).date()


def potong(teks, n):
    teks = " ".join(str(teks or "").split())
    if len(teks) <= n:
        return teks
    return teks[: n - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def tanpa_tanda(teks):
    return re.sub(r"\[\[|\]\]", "", teks or "")


def muat_riwayat():
    try:
        return json.loads(HISTORY.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return []


def simpan_riwayat(riwayat):
    HISTORY.parent.mkdir(exist_ok=True)
    HISTORY.write_text(json.dumps(riwayat[-120:], ensure_ascii=False, indent=2), encoding="utf-8")


def urutan_topik(tgl):
    """Topik hari ini lebih dulu, lalu topik berikutnya sebagai cadangan bila jurnalnya habis."""
    nama = list(TOPIK_BERMANFAAT)
    mulai = tgl.toordinal() % len(nama)
    return nama[mulai:] + nama[:mulai]


def cari_kandidat(tgl, topik, oa_key, terpakai):
    pool = cari_jurnal((TOPIK_BERMANFAAT[topik],), "Paling banyak dikutip", "Inggris", 40, oa_key, "", tgl.year - 5)
    segar = [x for x in pool if x["id"] not in terpakai and len(x.get("teks") or "") >= MIN_ABSTRAK]
    random.Random(f"{tgl.isoformat()}|{topik}").shuffle(segar)
    return segar


def pilih_jurnal(tgl, oa_key, groq_key, terpakai):
    """Cari jurnal baru dan minta Groq menulis kartunya. Coba beberapa jurnal bila kartu ditolak pemeriksaan."""
    nama_model = os.environ.get("GROQ_MODEL") or ""
    model, cadangan = urutkan_model(daftar_model_groq(groq_key))
    if nama_model:
        model = nama_model
    if not model:
        sys.exit("Tidak ada model Groq yang bisa dipakai. Periksa GROQ_API_KEY.")
    print("Model Groq:", model, "| cadangan:", cadangan)
    for topik in urutan_topik(tgl)[:4]:
        for item in cari_kandidat(tgl, topik, oa_key, terpakai)[:5]:
            try:
                kartu = buat_kartu_raw(groq_key, item["judul"], item["teks"], model, cadangan)
            except Exception as e:  # noqa: BLE001
                print("Kartu ditolak/gagal:", potong(str(e), 120))
                continue
            return topik, item, kartu
    sys.exit("Belum ada jurnal baru yang kartunya lolos pemeriksaan. Jalankan ulang nanti.")


def susun_konten(topik, item, kartu):
    tag, hashtag = TAG_TOPIK.get(topik, ("Sains", []))
    link = item.get("link") or (item["id"] if str(item.get("id", "")).startswith("http") else "")
    isi = tanpa_tanda(kartu["isi"])
    judul_kartu = tanpa_tanda(kartu["judul"])
    sumber = f"{potong(item['judul'], 200)} ({item.get('penulis') or 'penulis tidak dicantumkan'}, {item.get('tahun')}), {item.get('sumber', '-')}"
    caption = (
        f"{judul_kartu}\n\n{isi}\n\n"
        f"Sumber jurnal: {sumber}\n{('DOI: ' + link) if link else ''}\n\n"
        "Ini ringkasan sederhana dari abstrak jurnal, bukan saran medis atau profesional. "
        "Baca jurnal aslinya untuk detail lengkap.\n\n"
        + " ".join(HASHTAG_UMUM + hashtag)
    )
    akhir = f"\n\nSumber: {potong(item['judul'], 90)} ({item.get('tahun')})" + (f"\n{link}" if link else "")
    threads = potong(judul_kartu, 500 - len(akhir)) + akhir
    return {
        "topik": topik,
        "topic_tag": tag,
        "jurnal": {k: item.get(k) for k in ("id", "judul", "penulis", "tahun", "sumber", "link")},
        "kartu": {"judul": kartu["judul"], "isi": kartu["isi"]},
        "caption_ig": caption.strip()[:2150],
        "teks_threads": threads[:500],
    }


def gambar_slide(konten, folder):
    j, k = konten["jurnal"], konten["kartu"]
    slides = render_kartu(k["judul"], k["isi"], j["judul"], j["penulis"] or "", j["tahun"], j["sumber"] or "-", HANDLE)
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    paths = []
    for i, png in enumerate(slides, 1):
        p = folder / f"slide_{i:02d}.jpg"
        Image.open(io.BytesIO(png)).convert("RGB").save(p, "JPEG", quality=92, optimize=True)
        paths.append(p.relative_to(ROOT).as_posix())
    return paths


def bersihkan_gambar_lama(tgl):
    if not IMAGES.exists():
        return
    batas = tgl - datetime.timedelta(days=SIMPAN_HARI)
    for d in IMAGES.iterdir():
        try:
            if d.is_dir() and datetime.date.fromisoformat(d.name) < batas:
                shutil.rmtree(d)
        except ValueError:
            continue


def main():
    tgl = hari_ini()
    demo = os.environ.get("DEMO") == "1"
    riwayat = [] if demo else muat_riwayat()
    entri = next((h for h in riwayat if h.get("tanggal") == tgl.isoformat()), None)

    if entri and entri.get("konten") and os.environ.get("BARU") != "1":
        print("Konten hari ini sudah ada, dipakai lagi.")
        konten = entri["konten"]
    else:
        if demo:
            topik, item, kartu = "Tidur & Istirahat", DEMO_ITEM, DEMO_KARTU
        else:
            groq_key = os.environ.get("GROQ_API_KEY", "")
            if not groq_key:
                sys.exit("GROQ_API_KEY belum diisi di Secrets.")
            terpakai = {h.get("jurnal_id") for h in riwayat}
            topik, item, kartu = pilih_jurnal(tgl, os.environ.get("OPENALEX_API_KEY", ""), groq_key, terpakai)
        konten = susun_konten(topik, item, kartu)
        if entri and (entri.get("ig_id") or entri.get("threads_id")):
            sys.exit("Hari ini sudah ada postingan yang tayang; BARU=1 tidak boleh dipakai.")
        if entri:
            riwayat.remove(entri)
        riwayat.append({"tanggal": tgl.isoformat(), "topik": topik, "jurnal_id": item["id"], "konten": konten})
        if not demo:
            simpan_riwayat(riwayat)

    konten["gambar"] = gambar_slide(konten, IMAGES / tgl.isoformat())
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(konten, ensure_ascii=False, indent=2), encoding="utf-8")
    if not demo:
        bersihkan_gambar_lama(tgl)
    print("Topik:", konten["topik"], "| Topik Threads:", konten["topic_tag"])
    print("Jurnal:", konten["jurnal"]["judul"])
    print("\n--- Caption Instagram ---\n" + konten["caption_ig"])
    print("\n--- Teks Threads ---\n" + konten["teks_threads"])
    print("\nGambar:", ", ".join(konten["gambar"]))


if __name__ == "__main__":
    main()
