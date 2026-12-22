"""Penggambaran kartu 1080x1350 untuk carousel (tanpa ketergantungan Streamlit)."""
import functools
import io
import os
import re

import requests


KARTU_VERSI = 6  # naik jika cara membuat kartu berubah; kartu versi lama dibuat ulang


UKURAN_KARTU = (1080, 1350)  # rasio 4:5, pas untuk carousel Instagram / X


FONT_DIR = "fonts"


FONT_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/Poppins-{}.ttf"


FONT_SISTEM = {
    "Regular": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "C:\\Windows\\Fonts\\arial.ttf",
    ],
    "SemiBold": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "C:\\Windows\\Fonts\\arialbd.ttf",
    ],
    "Bold": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "C:\\Windows\\Fonts\\arialbd.ttf",
    ],
}


MERAH = (225, 40, 40)


HITAM = (15, 15, 15)


ABU = (110, 110, 110)


@functools.lru_cache(maxsize=None)
def muat_font(gaya, ukuran):
    """Poppins (diunduh sekali ke folder fonts/); bila gagal, pakai font bawaan sistem."""
    from PIL import ImageFont

    path = os.path.join(FONT_DIR, f"Poppins-{gaya}.ttf")
    if not os.path.exists(path):
        try:
            r = requests.get(FONT_URL.format(gaya), timeout=20)
            r.raise_for_status()
            if r.content[:4] not in (b"\x00\x01\x00\x00", b"true", b"OTTO"):
                raise ValueError("bukan berkas font")
            os.makedirs(FONT_DIR, exist_ok=True)
            with open(path, "wb") as f:
                f.write(r.content)
        except Exception:
            path = None
    for p in ([path] if path else []) + FONT_SISTEM[gaya]:
        try:
            return ImageFont.truetype(p, ukuran)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=ukuran)
    except TypeError:
        return ImageFont.load_default()


def _pecah_tanda(teks):
    """'a [[b c]] d' -> [('a', False), ('b', True), ('c', True), ('d', False)]"""
    hasil, tandai, akhir_spasi = [], False, True
    for bagian in re.split(r"(\[\[|\]\])", teks or ""):
        if bagian == "[[":
            tandai = True
        elif bagian == "]]":
            tandai = False
        elif bagian:
            kata = bagian.split()
            if kata and hasil and not akhir_spasi and not bagian[0].isspace():
                hasil[-1] = (hasil[-1][0] + kata.pop(0), hasil[-1][1])  # tanda baca menempel: "[[agresif]]."
            hasil += [(k, tandai) for k in kata]
            akhir_spasi = bagian[-1].isspace()
    return hasil


def _tanpa_tanda(teks):
    return (teks or "").replace("[[", "").replace("]]", "")


def _huruf_awal_besar(kata):
    return kata[:1].upper() + kata[1:]


def _susun_baris(draw, token, font_untuk, lebar):
    """token: [(kata, gaya)] -> daftar baris [(kata, gaya, x)] dengan pemenggalan otomatis."""
    baris, cur, x = [], [], 0.0
    for kata, gaya in token:
        f = font_untuk(gaya)
        w = draw.textlength(kata, font=f)
        spasi = draw.textlength(" ", font=f)
        if cur and x + w > lebar:
            baris.append(cur)
            cur, x = [], 0.0
        cur.append((kata, gaya, x))
        x += w + spasi
    if cur:
        baris.append(cur)
    return baris


def _gambar_baris(draw, baris, font_untuk, warna_untuk, x0, y0, tinggi_baris):
    for n, b in enumerate(baris):
        for kata, gaya, x in b:
            draw.text((x0 + x, y0 + n * tinggi_baris), kata, font=font_untuk(gaya), fill=warna_untuk(gaya))


def _teks_tengah(draw, teks, font, y, warna, lebar_kanvas):
    w = draw.textlength(teks, font=font)
    draw.text(((lebar_kanvas - w) / 2, y), teks, font=font, fill=warna)


def _potong_font(draw, teks, gaya, ukuran, lebar):
    """Kecilkan font sampai teks muat satu baris; bila masih terlalu panjang, beri '...'."""
    while ukuran > 20 and draw.textlength(teks, font=muat_font(gaya, ukuran)) > lebar:
        ukuran -= 2
    f = muat_font(gaya, ukuran)
    while len(teks) > 4 and draw.textlength(teks, font=f) > lebar:
        teks = teks[:-2].rstrip() + "…"
        teks = teks[:-1].rstrip() + "…" if draw.textlength(teks, font=f) > lebar else teks
    return teks, f


def _ke_png(img):
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def gambar_judul(judul, handle=""):
    """Slide 1: kalimat kesimpulan besar, frasa kunci berwarna merah."""
    from PIL import Image, ImageDraw

    W, H = UKURAN_KARTU
    img = Image.new("RGB", UKURAN_KARTU, "white")
    d = ImageDraw.Draw(img)
    token = [(_huruf_awal_besar(k), "merah" if t else "hitam") for k, t in _pecah_tanda(judul)]
    margin, lebar, tinggi_maks = 100, W - 200, H - 440
    ukuran = 104
    while True:
        font = muat_font("Bold", ukuran)
        tinggi_baris = int(ukuran * 1.32)
        baris = _susun_baris(d, token, lambda g: font, lebar)
        muat_lebar = all(d.textlength(k, font=font) <= lebar for k, _ in token)
        if (muat_lebar and len(baris) * tinggi_baris <= tinggi_maks) or ukuran <= 40:
            break
        ukuran -= 4
    y0 = (H - len(baris) * tinggi_baris) // 2
    _gambar_baris(d, baris, lambda g: font, lambda g: MERAH if g == "merah" else HITAM, margin, y0, tinggi_baris)
    if handle:
        _teks_tengah(d, handle, muat_font("Bold", 30), H - 110, HITAM, W)
    return _ke_png(img)


def gambar_jurnal(judul, penulis, tahun, sumber, isi, handle=""):
    """Slide 2: tampilan halaman muka jurnal + ringkasan 'Penelitian ini ...' dengan temuan inti ditebalkan."""
    from PIL import Image, ImageDraw

    W, H = UKURAN_KARTU
    img = Image.new("RGB", UKURAN_KARTU, "white")
    d = ImageDraw.Draw(img)
    margin, lebar = 90, W - 180
    sumber = (sumber or "").strip()
    if sumber in ("", "-") or sumber.startswith("Dokumen unggahan"):
        sumber = "Jurnal Ilmiah"

    # kepala: nama jurnal
    teks_s, f_s = _potong_font(d, sumber, "SemiBold", 38, lebar)
    _teks_tengah(d, teks_s, f_s, 100, HITAM, W)
    d.line([(margin, 165), (W - margin, 165)], fill=(205, 205, 205), width=3)

    # judul
    d.text((margin, 205), "TINJAUAN JURNAL", font=muat_font("SemiBold", 24), fill=MERAH)
    token_j = [(k, "j") for k in (judul or "").split()]
    for ukuran in range(48, 29, -2):
        fj = muat_font("SemiBold", ukuran)
        baris_j = _susun_baris(d, token_j, lambda g: fj, lebar)
        if len(baris_j) <= 5:
            break
    baris_j = baris_j[:5]
    th = int(ukuran * 1.3)
    _gambar_baris(d, baris_j, lambda g: fj, lambda g: HITAM, margin, 250, th)
    y = 250 + len(baris_j) * th + 12

    # penulis · tahun
    info = " · ".join(str(x) for x in [penulis, tahun] if x)
    if info:
        teks_i, f_i = _potong_font(d, info, "Regular", 28, lebar)
        d.text((margin, y), teks_i, font=f_i, fill=ABU)
        y += 52
    y += 14
    d.line([(margin, y), (W - margin, y)], fill=(205, 205, 205), width=3)
    y += 44

    # ringkasan: kata biasa tipis, temuan inti (ditandai) tebal
    token = [(k, "tebal" if t else "biasa") for k, t in _pecah_tanda(isi)]
    sisa = H - 150 - y
    for ukuran in range(60, 33, -2):
        fonts = {"biasa": muat_font("Regular", ukuran), "tebal": muat_font("Bold", ukuran)}
        tb = int(ukuran * 1.5)
        baris = _susun_baris(d, token, lambda g: fonts[g], lebar)
        if len(baris) * tb <= sisa:
            break
    _gambar_baris(
        d, baris[: max(1, sisa // tb)], lambda g: fonts[g], lambda g: HITAM if g == "tebal" else (70, 70, 70),
        margin, y, tb,
    )
    if handle:
        _teks_tengah(d, handle, muat_font("Bold", 30), H - 110, HITAM, W)
    return _ke_png(img)


def render_kartu(judul_k, isi_k, judul, penulis, tahun, sumber, handle):
    """Dua slide PNG (bytes) untuk satu jurnal. Ber-cache agar tidak digambar ulang tiap interaksi."""
    return (
        gambar_judul(judul_k, handle),
        gambar_jurnal(judul, penulis, tahun, sumber, isi_k, handle),
    )
