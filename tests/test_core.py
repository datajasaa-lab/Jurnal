import io
import json

import pytest
from PIL import Image

from jurnal_core import gambar, kartu_ai, pencarian


def test_rebuild_abstract_menyusun_kata_sesuai_posisi():
    inv = {"Sleep": [0], "improves": [1], "memory": [2, 4], "and": [3]}
    assert pencarian.rebuild_abstract(inv) == "Sleep improves memory and memory"
    assert pencarian.rebuild_abstract(None) == ""


def test_skor_kecocokan_mendeteksi_kata_kunci():
    kata = pencarian._kata_inti("sleep quality")
    cakupan, _ = pencarian.skor_kecocokan(kata, "Sleep and health", "Quality of rest matters")
    assert cakupan == 1.0
    cakupan, _ = pencarian.skor_kecocokan(kata, "Cooking pasta", "Tomato sauce")
    assert cakupan == 0.0


ABSTRAK = (
    "We studied 120 adults. Participants who slept 8 hours reported better memory than those "
    "who slept 5 hours. Sleep quality also improved mood."
)
KUTIPAN = "Participants who slept 8 hours reported better memory than those who slept 5 hours."


def test_kutipan_valid_harus_berasal_dari_abstrak():
    assert kartu_ai._kutipan_valid(KUTIPAN, ABSTRAK)
    assert not kartu_ai._kutipan_valid("Eating more sugar makes people run faster every day", ABSTRAK)
    assert not kartu_ai._kutipan_valid("terlalu pendek", ABSTRAK)


def test_angka_aman_menolak_angka_karangan():
    assert kartu_ai._angka_aman("tidur 8 jam", ABSTRAK)
    assert not kartu_ai._angka_aman("tidur 9 jam", ABSTRAK)


def _jawaban(**ubah):
    data = {
        "kutipan": KUTIPAN,
        "temuan": "Orang yang tidur 8 jam punya ingatan lebih baik daripada yang tidur 5 jam.",
        "judul": "Gua mulai tidur 8 jam biar ingatan lebih tajam setelah baca jurnal ini.",
        "isi": "Penelitian ini menemukan orang yang tidur 8 jam punya [[ingatan lebih baik]] daripada yang tidur 5 jam.",
    }
    data.update(ubah)
    return json.dumps(data)


def test_ambil_kartu_menerima_jawaban_yang_benar():
    kartu = kartu_ai._ambil_kartu(_jawaban(), ABSTRAK)
    assert kartu and kartu["judul"].endswith("jurnal ini.")
    assert kartu["versi"] == gambar.KARTU_VERSI


@pytest.mark.parametrize(
    "ubah",
    [
        {"kutipan": "Kalimat ini sama sekali tidak ada di dalam abstrak jurnal itu"},
        {"isi": "Penelitian ini menemukan tidur 9 jam membuat ingatan [[jauh lebih baik]] dari biasanya."},
        {"judul": "Terlalu pendek"},
    ],
)
def test_ambil_kartu_menolak_jawaban_bermasalah(ubah):
    assert kartu_ai._ambil_kartu(_jawaban(**ubah), ABSTRAK) is None


def test_render_kartu_menghasilkan_dua_png_ukuran_benar():
    slide1, slide2 = gambar.render_kartu(
        "Gua mulai tidur 8 jam biar ingatan lebih tajam setelah baca jurnal ini.",
        "Penelitian ini menemukan orang yang tidur 8 jam punya [[ingatan lebih baik]].",
        "Sleep duration and memory in adults", "A. Penulis, B. Penulis", 2023, "Journal of Sleep", "@datajasaa",
    )
    for data in (slide1, slide2):
        img = Image.open(io.BytesIO(data))
        assert img.size == gambar.UKURAN_KARTU


def test_urutkan_model_mengutamakan_model_biasa():
    from jurnal_core.groq_util import urutkan_model

    pilihan = ["openai/gpt-oss-120b", "llama-3.1-8b-instant", "llama-3.3-70b-versatile", "qwen3-32b"]
    assert urutkan_model(pilihan) == ("llama-3.3-70b-versatile", "llama-3.1-8b-instant")
    assert urutkan_model([]) == ("", "")
    assert urutkan_model(["openai/gpt-oss-120b"]) == ("openai/gpt-oss-120b", "openai/gpt-oss-120b")
