import json

import pytest

from bot import publish as pub

KONTEN = {
    "topik": "Tidur & Istirahat", "topic_tag": "Tidur", "caption_ig": "caption", "teks_threads": "teks",
    "gambar": ["images/2026-12-22/slide_01.jpg", "images/2026-12-22/slide_02.jpg"],
}


@pytest.fixture
def pasang(tmp_path, monkeypatch):
    (tmp_path / "out").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "out" / "content.json").write_text(json.dumps(KONTEN), encoding="utf-8")
    monkeypatch.setattr(pub, "CONTENT", tmp_path / "out" / "content.json")
    monkeypatch.setattr(pub, "HISTORY", tmp_path / "data" / "riwayat_bot.json")
    monkeypatch.setattr(pub, "TODAY", "2026-12-22")
    monkeypatch.setattr(pub, "REPO", "pemilik/repo")
    monkeypatch.setattr(pub, "wait_url", lambda url: True)
    monkeypatch.setattr(pub.time, "sleep", lambda s: None)
    monkeypatch.setattr(pub, "IG_TOKEN", "ig-token")
    monkeypatch.setattr(pub, "IG_ID", "111")
    monkeypatch.setattr(pub, "TH_TOKEN", "th-token")
    monkeypatch.setattr(pub, "TH_ID", "222")
    monkeypatch.delenv("FORCE", raising=False)
    panggilan = []

    def api(method, url, **kw):
        panggilan.append((method, url.rsplit("/", 1)[-1], (kw.get("data") or {}).get("media_type")))
        return {"id": f"id{len(panggilan)}", "status": "FINISHED", "status_code": "FINISHED", "expires_in": 86400 * 59}

    monkeypatch.setattr(pub, "api", api)
    return tmp_path, panggilan


def test_posting_ke_kedua_platform_dan_catat_riwayat(pasang):
    tmp, panggilan = pasang
    pub.main()
    riwayat = json.loads((tmp / "data" / "riwayat_bot.json").read_text(encoding="utf-8"))
    assert riwayat[0]["ig_id"] and riwayat[0]["threads_id"]
    jenis = [p[2] for p in panggilan]
    assert jenis.count("CAROUSEL") == 2 and jenis.count("IMAGE") == 2


def test_threads_menunggu_setiap_gambar_sebelum_carousel(pasang):
    _, panggilan = pasang
    pub.post_threads(KONTEN, ["u1", "u2"])
    urutan = [(m, u, t) for m, u, t in panggilan]
    idx_carousel = next(i for i, p in enumerate(urutan) if p[2] == "CAROUSEL")
    cek_anak = [p for p in urutan[:idx_carousel] if p[0] == "GET"]
    assert len(cek_anak) == 2


def test_platform_yang_sudah_tayang_dilewati(pasang):
    tmp, panggilan = pasang
    (tmp / "data" / "riwayat_bot.json").write_text(
        json.dumps([{"tanggal": "2026-12-22", "ig_id": "a", "threads_id": "b"}]), encoding="utf-8")
    pub.main()
    assert not [p for p in panggilan if p[2] in ("IMAGE", "CAROUSEL")]


def test_kegagalan_threads_tetap_mencatat_instagram(pasang, monkeypatch):
    tmp, _ = pasang
    monkeypatch.setattr(pub, "post_threads", lambda c, u: (_ for _ in ()).throw(RuntimeError("gagal")))
    with pytest.raises(SystemExit):
        pub.main()
    riwayat = json.loads((tmp / "data" / "riwayat_bot.json").read_text(encoding="utf-8"))
    assert riwayat[0]["ig_id"] and "threads_id" not in riwayat[0]
