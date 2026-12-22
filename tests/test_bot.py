import datetime
import json

import pytest

from bot import generate as gen
from jurnal_core.topik import TOPIK_BERMANFAAT

TGL = datetime.date(2026, 12, 22)
ABSTRAK = "Participants who slept 8 hours reported better memory than those who slept 5 hours. " * 6


def _item(i, judul="Judul jurnal"):
    return {"id": f"https://doi.org/10.1/{i}", "judul": f"{judul} {i}", "tahun": 2023, "penulis": "A. B.",
            "sumber": "Jurnal X", "link": f"https://doi.org/10.1/{i}", "teks": ABSTRAK, "sitasi": 100 - i}


@pytest.fixture
def lingkungan(tmp_path, monkeypatch):
    monkeypatch.setattr(gen, "ROOT", tmp_path)
    monkeypatch.setattr(gen, "HISTORY", tmp_path / "data" / "riwayat_bot.json")
    monkeypatch.setattr(gen, "IMAGES", tmp_path / "images")
    monkeypatch.setattr(gen, "OUT", tmp_path / "out" / "content.json")
    monkeypatch.setattr(gen, "hari_ini", lambda: TGL)
    monkeypatch.setenv("GROQ_API_KEY", "kunci-palsu")
    monkeypatch.delenv("DEMO", raising=False)
    monkeypatch.delenv("BARU", raising=False)
    monkeypatch.setattr(gen, "daftar_model_groq", lambda k: ["llama-3.3-70b-versatile"])
    panggilan = []
    monkeypatch.setattr(gen, "cari_jurnal", lambda *a, **k: [_item(i) for i in range(6)])

    def kartu(key, judul, teks, model, cadangan):
        panggilan.append(judul)
        return {"judul": "Gua mulai tidur 8 jam biar ingatan lebih tajam setelah baca jurnal ini.",
                "isi": "Penelitian ini menemukan tidur cukup membuat [[ingatan lebih baik]]."}

    monkeypatch.setattr(gen, "buat_kartu_raw", kartu)
    return tmp_path, panggilan


def test_membuat_konten_dan_menyimpan_riwayat(lingkungan):
    tmp, _ = lingkungan
    gen.main()
    konten = json.loads((tmp / "out" / "content.json").read_text(encoding="utf-8"))
    assert len(konten["gambar"]) == 2 and all((tmp / p).exists() for p in konten["gambar"])
    riwayat = json.loads((tmp / "data" / "riwayat_bot.json").read_text(encoding="utf-8"))
    assert len(riwayat) == 1 and riwayat[0]["tanggal"] == "2026-12-22"
    assert "jurnal_id" in riwayat[0]


def test_jalan_ulang_di_hari_sama_memakai_konten_yang_sama(lingkungan):
    tmp, panggilan = lingkungan
    gen.main()
    pertama = (tmp / "out" / "content.json").read_text(encoding="utf-8")
    jumlah = len(panggilan)
    gen.main()
    assert len(panggilan) == jumlah  # tidak memanggil Groq lagi
    assert (tmp / "out" / "content.json").read_text(encoding="utf-8") == pertama


def test_tidak_mengulang_jurnal_yang_sudah_dipakai(lingkungan):
    tmp, _ = lingkungan
    riwayat = [{"tanggal": "2026-12-21", "jurnal_id": f"https://doi.org/10.1/{i}"} for i in range(5)]
    gen.simpan_riwayat(riwayat)
    gen.main()
    konten = json.loads((tmp / "out" / "content.json").read_text(encoding="utf-8"))
    assert konten["jurnal"]["id"] == "https://doi.org/10.1/5"


def test_baru_ditolak_bila_sudah_tayang(lingkungan, monkeypatch):
    gen.main()
    riwayat = gen.muat_riwayat()
    riwayat[-1]["ig_id"] = "123"
    gen.simpan_riwayat(riwayat)
    monkeypatch.setenv("BARU", "1")
    with pytest.raises(SystemExit):
        gen.main()


def test_semua_topik_punya_tag_threads_satu_kata():
    assert set(TOPIK_BERMANFAAT) == set(gen.TAG_TOPIK)
    for tag, hashtag in gen.TAG_TOPIK.values():
        assert 1 <= len(tag) <= 50 and not any(c in tag for c in " .&")
        assert all(h.startswith("#") for h in hashtag)


def test_teks_threads_tidak_melebihi_500_karakter():
    item = _item(1, judul="Judul sangat panjang " * 20)
    kartu = {"judul": "Gua mulai kebiasaan baru " * 12, "isi": "isi"}
    konten = gen.susun_konten("Tidur & Istirahat", item, kartu)
    assert len(konten["teks_threads"]) <= 500
    assert len(konten["caption_ig"]) <= 2200
    assert "[[" not in konten["caption_ig"]


def test_topik_berganti_setiap_hari():
    a = gen.urutan_topik(TGL)[0]
    b = gen.urutan_topik(TGL + datetime.timedelta(days=1))[0]
    assert a != b and sorted(gen.urutan_topik(TGL)) == sorted(TOPIK_BERMANFAAT)
