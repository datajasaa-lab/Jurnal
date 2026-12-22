"""Pembuatan isi kartu lewat Groq, dengan pemeriksaan agar berpijak pada abstrak."""
import json
import re
import time

from .gambar import KARTU_VERSI, _tanpa_tanda
from .groq_util import _datar, _lama_tunggu, _minta_json


def _norm(teks):
    return re.sub(r"\W+", " ", (teks or "").lower()).strip()


def _kutipan_valid(kutipan, abstrak):
    """Kutipan harus benar-benar berasal dari abstrak (cocok persis, atau hampir semua katanya ada)."""
    kata = _norm(kutipan).split()
    if len(kata) < 4:
        return False
    a = _norm(abstrak)
    if _norm(kutipan) in a:
        return True
    ada = set(a.split())
    return sum(w in ada for w in kata) / len(kata) >= 0.9


def _angka_aman(teks_kartu, abstrak):
    """Angka di kartu harus ada di abstrak (mencegah angka karangan)."""
    pola = r"\d+(?:[.,]\d+)?"
    return set(re.findall(pola, teks_kartu)) <= set(re.findall(pola, abstrak))


GANTI_KATA = [
    (r"\bbahwa\s+", ""), (r"\bterhadap\b", "ke"), (r"\bsignifikan\b", "jelas"),
    (r"\bberpengaruh\b", "berdampak"), (r"\bvariabel\b", "hal"), (r"\bimplementasi\b", "penerapan"),
    (r"\befektivitas\b", "manfaat"), (r"\bkorelasi\b", "hubungan"), (r"\bkognitif\b", "daya pikir"),
    (r"\bintervensi\b", "program"), (r"\bprevalensi\b", "jumlah kasus"), (r"\boptimal\b", "maksimal"),
    (r"^\W*gua baru sadar(?:\s+kalau)?\s*", ""),
]


def _sederhanakan(teks):
    """Ganti istilah sulit dengan kata sehari-hari (lebih cepat daripada menolak lalu meminta ulang ke Groq)."""
    for pola, ganti in GANTI_KATA:
        teks = re.sub(pola, ganti, teks, flags=re.I)
    teks = re.sub(r"\s+", " ", teks).strip()
    return teks[:1].upper() + teks[1:]


def _ambil_kartu(teks, abstrak=""):
    """Baca JSON kartu dari jawaban model. Kembalikan dict kartu, atau None bila tidak lolos pemeriksaan."""
    teks = re.sub(r"<think>.*?</think>", "", teks or "", flags=re.S).strip()
    data = {}
    mulai, akhir = teks.find("{"), teks.rfind("}")
    if mulai != -1 and akhir > mulai:
        try:
            data = json.loads(teks[mulai : akhir + 1], strict=False)
        except Exception:
            data = {}
    hasil = {}
    for kunci in ("kutipan", "temuan", "judul", "isi"):
        nilai = _datar(data.get(kunci)) if isinstance(data, dict) else ""
        if not nilai:
            m = re.search(r'"%s"\s*:\s*"(.*?)"\s*(?:,\s*"|\}|$)' % kunci, teks, re.S)
            nilai = m.group(1).replace('\\"', '"').replace("\\n", " ") if m else ""
        hasil[kunci] = re.sub(r"\s+", " ", nilai).strip()
    judul, isi = _sederhanakan(hasil["judul"]), _sederhanakan(hasil["isi"])
    if len(judul) < 15 or len(isi) < 30 or len(hasil["temuan"]) < 10:
        return None
    if abstrak and not _kutipan_valid(hasil["kutipan"], abstrak):
        return None  # tidak berpijak pada abstrak
    if abstrak and not _angka_aman(_tanpa_tanda(f"{judul} {isi} {hasil['temuan']}"), abstrak):
        return None  # ada angka yang tidak ada di abstrak
    if len(judul.split()) > 22:
        return None
    if "jurnal ini" not in judul.lower():
        judul = judul.rstrip(" .!") + " setelah baca jurnal ini."
    if judul[-1] not in ".!":
        judul += "."
    return {
        "judul": judul[:260],
        "isi": isi[:600],
        "temuan": hasil["temuan"][:400],
        "kutipan": hasil["kutipan"][:400],
        "versi": KARTU_VERSI,
    }


def buat_kartu_raw(api_key, judul, teks, model, cadangan=""):
    """Minta model menulis kesimpulan satu kalimat gaya 'Gua berusaha ... setelah baca jurnal ini.' + ringkasan."""
    from groq import Groq

    client = Groq(api_key=api_key, timeout=45, max_retries=0)
    saran = """Pilih cara membuka SESUAI JENIS TEMUAN di abstrak (jangan asal pilih, dan jangan selalu "Ternyata"):
   - Temuan menunjukkan sesuatu yang bisa dilakukan dan membantu → buka dengan tindakan: "Gua mulai ...", "Gua coba ... biar ...", "Biar ..., gua ...".
   - Temuan menunjukkan risiko atau dampak buruk → buka dengan kewaspadaan: "Kalau ..., ...", "Gua jadi lebih hati-hati ...", "Gua kurangin ...".
   - Temuan berlawanan dengan anggapan umum atau mengejutkan → baru boleh "Ternyata ...".
   - Temuan berupa perbandingan → "... lebih ... daripada ...".
   - Temuan hanya gambaran/kondisi tanpa saran → "Gua jadi lebih paham ...", "Sekarang gua tahu ...".
   - Abstrak tidak memuat hasil → buka dengan rasa penasaran tentang hal yang diteliti."""
    prompt = f"""Kamu menulis kartu media sosial dari sebuah jurnal ilmiah untuk orang awam. \
Isinya WAJIB berpijak pada abstrak di bawah, tidak boleh memakai pengetahuan lain dan tidak boleh mengarang.

Judul: {judul}
Abstrak: {teks[:3500]}

Isi empat kunci JSON ini, berurutan:
1. "kutipan": satu kalimat yang DISALIN PERSIS dari abstrak (bahasa aslinya, jangan diubah) yang memuat hasil utama. \
Bila abstrak tidak memuat hasil, salin kalimat tentang tujuan penelitiannya.
2. "temuan": isi "kutipan" itu dalam satu kalimat Bahasa Indonesia sehari-hari. Sebut apa memengaruhi apa dan arahnya \
(naik/turun, makin/kurang). Ganti istilah akademik dan istilah sulit dengan kata yang dipakai orang sehari-hari. Jangan menambah hal yang tidak ada di kutipan.
3. "judul": satu kalimat pendek (maksimal 18 kata) seperti orang yang baru selesai baca jurnal ini lalu cerita ke \
teman: apa manfaat atau pelajaran yang bisa dipakai dari temuan itu. Sesuaikan cara membukanya dengan isi temuan, \
pembukanya harus cocok dengan isi temuan, bukan pola yang sama setiap kali.
   {saran}
   BAHASA HARUS SANGAT MUDAH: bayangkan pembacanya anak SMP atau orang tua yang tidak pernah baca jurnal.
   - Pakai kata sehari-hari dan kalimat pendek. Satu kalimat, satu ide.
   - Kalau ada istilah ilmiah atau penyakit/teknologi yang sulit, ganti dengan kata yang dipakai orang sehari-hari \
(contoh gaya penggantian: "hipertensi" jadi "tekanan darah tinggi", "kognitif" jadi "daya pikir", \
"produktivitas" jadi "kerja jadi lebih lancar").
   - Pakai kata konkret, bukan kata abstrak. Hindari singkatan dan istilah bahasa Inggris, kecuali yang umum dipakai orang.
   - Boleh kata lisan (bikin, gampang, biar, soalnya, ternyata, gak), tapi jangan berlebihan dan jangan pakai slang yang aneh.
   - Dilarang: bahwa, terhadap, signifikan, berpengaruh, variabel, implementasi, efektivitas, korelasi, kognitif, faktor, \
optimal, intervensi, prevalensi. Jangan membuka dengan "Gua baru sadar".
   Syarat isi: topik dan arah hasilnya harus sama dengan "temuan" (jangan dibalik, jangan menambah hal baru). \
Tindakan hanya boleh ditulis bila memang langsung mengikuti temuan; bila temuan hanya gambaran, tuliskan manfaat \
pengetahuannya (misalnya jadi lebih waspada atau lebih paham) tanpa mengarang tindakan. Bila abstrak tidak memuat hasil, \
ceritakan hal yang diteliti dengan nada penasaran.
   Tandai 1-2 frasa kunci dengan [[ ]]. Akhiri dengan "setelah baca jurnal ini." (atau "habis baca jurnal ini.").
4. "isi": 1-2 kalimat (25-45 kata) diawali "Penelitian ini ...", bahasa sangat mudah seperti menjelaskan ke anak SMP, kalimat pendek, tanpa istilah teknis \
(misal "gabungan 60 penelitian" bukan "meta-analisis"). Tandai temuan inti dengan [[ ]].

Aturan: angka hanya boleh ditulis bila ada di abstrak. Jangan memakai tanda tanya. \
Jawab HANYA dengan satu objek JSON berisi kunci "kutipan", "temuan", "judul", "isi"."""
    daftar_model = [model] + ([cadangan] if cadangan and cadangan != model else [])
    error_terakhir = None
    for m in daftar_model:
        pakai_json, ekstra, ditolak = True, True, 0
        nalar = any(k in m.lower() for k in ("gpt-oss", "qwen3", "r1", "deepseek"))
        for percobaan in range(1, 8):  # percobaan ekstra hanya terpakai untuk menunggu batas token per menit
            if ditolak >= 3:  # 3 kali tidak lolos pemeriksaan: pindah ke model cadangan
                break
            try:
                suhu = (0.2, 0.55, 0.85)[ditolak]  # jawaban berikutnya dibuat berbeda, bukan mengulang yang ditolak
                kartu = _ambil_kartu(
                    _minta_json(client, m, prompt, pakai_json, ekstra, suhu=suhu, maks=1400 if nalar else 700),
                    f"{judul} {teks}",
                )
                if kartu:
                    return kartu
                ditolak += 1
            except Exception as e:
                error_terakhir = e
                pesan = str(e)
                if "429" in pesan:
                    tunggu = _lama_tunggu(pesan)
                    if tunggu is None or tunggu > 45:
                        break
                    time.sleep(max(tunggu, 2 * percobaan))
                elif any(k in pesan for k in ("503", "502", "overloaded", "timed out", "timeout")):
                    time.sleep(3 * percobaan)
                elif ekstra and "reasoning" in pesan.lower():
                    ekstra = False
                elif pakai_json and ("response_format" in pesan or "json" in pesan.lower()):
                    pakai_json = False
                else:
                    break
    if error_terakhir:
        raise error_terakhir
    raise RuntimeError(
        "Kartu tidak lolos pemeriksaan (kalimatnya tidak berpijak pada abstrak), jadi tidak ditampilkan. "
        "Coba lagi atau ganti model."
    )
