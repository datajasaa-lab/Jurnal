"""Pencarian jurnal lewat OpenAlex (tanpa ketergantungan Streamlit)."""
import re
import time

import requests

# ---------------------------------------------------------------- pencarian jurnal
OPENALEX_URL = "https://api.openalex.org/works"

STOP = {
    "dan", "yang", "di", "ke", "dari", "untuk", "dengan", "pada", "dalam", "atau", "serta",
    "the", "of", "and", "in", "on", "for", "to", "a", "an", "by", "with", "at", "as", "or",
}


def rebuild_abstract(inv):
    """OpenAlex menyimpan abstrak sebagai inverted index; susun kembali."""
    if not inv:
        return ""
    pos = {}
    for word, idxs in inv.items():
        for i in idxs:
            pos[i] = word
    return " ".join(pos[i] for i in sorted(pos))


def _tokens(teks):
    return re.findall(r"\w+", (teks or "").lower())


def _kata_inti(teks):
    """Kata penting dari kata kunci (tanpa kata sambung)."""
    return [w for w in _tokens(teks) if w not in STOP and len(w) > 1]


def _stem(w):
    """Potong ringan agar 'manage' cocok dengan 'management', 'managers', dst."""
    return w if len(w) <= 5 else w[:5]


def skor_kecocokan(kata, judul, abstrak):
    """Kembalikan (cakupan, skor): seberapa banyak kata kunci muncul di judul/abstrak."""
    if not kata:
        return 0.0, 0.0
    tj, ta = _tokens(judul), _tokens(abstrak)
    cocok, poin = 0, 0
    for k in kata:
        s = _stem(k)
        di_j = any(t.startswith(s) for t in tj)
        di_a = any(t.startswith(s) for t in ta)
        cocok += di_j or di_a
        poin += (2 if di_j else 0) + (1 if di_a else 0)
    frasa = " ".join(kata)
    bonus = 0.3 if frasa in " ".join(tj) else 0.15 if frasa in " ".join(ta) else 0.0
    return cocok / len(kata), poin / (3 * len(kata)) + bonus


def _panggil(params):
    r = None
    for i in range(3):  # coba lagi bila server sibuk
        r = requests.get(OPENALEX_URL, params=params, timeout=30)
        if r.status_code not in (429, 502, 503, 504):
            break
        time.sleep(1 + i)
    r.raise_for_status()
    return r.json().get("results", [])


def _ubah(w):
    loc = w.get("primary_location") or {}
    penulis = ", ".join(a["author"]["display_name"] for a in (w.get("authorships") or [])[:3])
    return {
        "id": w.get("doi") or w.get("id") or w.get("title"),
        "judul": w.get("title") or "(tanpa judul)",
        "tahun": w.get("publication_year"),
        "tanggal": w.get("publication_date") or "",
        "link": w.get("doi"),
        "sitasi": w.get("cited_by_count", 0),
        "teks": rebuild_abstract(w.get("abstract_inverted_index")),
        "penulis": penulis,
        "sumber": (loc.get("source") or {}).get("display_name", "-"),
    }


def cari_jurnal(varian, urut, bahasa, jumlah, oa_key, bidang="", dari_tahun=None):
    """
    Cari jurnal yang benar-benar memuat kata kunci di judul/abstrak.
    Tahap 1: frasa persis. Tahap 2 (jika hasil kurang): semua kata harus muncul.
    Setiap hasil lalu diperiksa ulang dan diurutkan sesuai pilihan pengguna.
    """
    dasar = ["has_abstract:true", "type:article"]
    if dari_tahun:
        dasar.append(f"from_publication_date:{dari_tahun}-01-01")
    if bahasa != "Semua":
        dasar.append("language:" + {"Indonesia": "id", "Inggris": "en"}[bahasa])
    urut_api = {
        "Paling relevan": "relevance_score:desc",
        "Paling banyak dikutip": "cited_by_count:desc",
        "Terbaru": "publication_date:desc",
    }[urut]
    per_page = min(100, max(25, jumlah * 4))

    daftar = []
    for v in varian:
        kata = _kata_inti(v)
        if kata:
            daftar.append((kata, " ".join(kata)))

    tahap = [
        lambda kata, frasa: f'"{frasa}"',
        lambda kata, frasa: "(" + " AND ".join(kata) + ")" if len(kata) > 1 else None,
    ]
    pool, galat = {}, None
    for buat_q in tahap:
        for kata, frasa in daftar:
            q = buat_q(kata, frasa)
            if not q:
                continue
            if bidang:
                q = f'({q}) AND ("{bidang}")'
            params = {
                "search": frasa,
                "filter": ",".join(dasar + [f"title_and_abstract.search:{q}"]),
                "sort": urut_api,
                "per-page": per_page,
                "select": "id,title,publication_year,publication_date,doi,cited_by_count,"
                "abstract_inverted_index,authorships,primary_location",
            }
            if oa_key:
                params["api_key"] = oa_key
            try:
                hasil_api = _panggil(params)
            except Exception as e:
                galat = e
                continue
            for w in hasil_api:
                item = _ubah(w)
                cakupan, skor = skor_kecocokan(kata, item["judul"], item["teks"])
                if cakupan < 0.6:  # buang yang tidak sungguh memuat kata kunci
                    continue
                item["skor"] = skor
                lama = pool.get(item["id"])
                if not lama or skor > lama["skor"]:
                    pool[item["id"]] = item
        if len(pool) >= jumlah:
            break

    if not pool and galat:
        raise galat
    hasil = list(pool.values())
    if urut == "Paling relevan":
        hasil.sort(key=lambda x: (x["skor"], x["sitasi"]), reverse=True)
    elif urut == "Paling banyak dikutip":
        hasil.sort(key=lambda x: x["sitasi"], reverse=True)
    else:
        hasil.sort(key=lambda x: x["tanggal"], reverse=True)
    return hasil[:jumlah]
