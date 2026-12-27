import json
import urllib.error

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api


@pytest.fixture
def client(tmp_path, monkeypatch):
    data = pd.DataFrame(
        [
            {
                "StockCode": "ITEM-PESAN",
                "Status": "PESAN",
                "Reorder_point_unit": 12.345,
                "Stok_saat_ini_asumsi_unit": 7,
                "Safety_stock_unit": 2.5,
                "Lead_time_asumsi_hari": 7,
                "Rata_rata_penjualan_harian_unit": 2.0,
            },
            {
                "StockCode": "ITEM-SAFETY",
                "Status": "PESAN",
                "Reorder_point_unit": 12.345,
                "Stok_saat_ini_asumsi_unit": 10,
                "Safety_stock_unit": 5.345,
                "Lead_time_asumsi_hari": 7,
                "Rata_rata_penjualan_harian_unit": 1.234,
            },
            {
                "StockCode": "ITEM-AMAN",
                "Status": "AMAN",
                "Reorder_point_unit": 5.0,
                "Stok_saat_ini_asumsi_unit": 20,
                "Safety_stock_unit": 1.0,
                "Lead_time_asumsi_hari": 7,
                "Rata_rata_penjualan_harian_unit": 0.5,
            },
        ]
    )
    file_rekomendasi = tmp_path / "rekomendasi.csv"
    data.to_csv(file_rekomendasi, index=False)
    monkeypatch.setattr(api, "FILE_REKOMENDASI", file_rekomendasi)
    monkeypatch.setattr(
        api,
        "baca_nama_barang",
        lambda: {
            "ITEM-PESAN": "Barang perlu dipesan",
            "ITEM-SAFETY": "Barang dengan safety stock",
            "ITEM-AMAN": "Barang aman",
        },
    )
    monkeypatch.setenv("KUNCI_ADMIN", "admin-uji-123")
    monkeypatch.setenv("KUNCI_STAF", "staf-uji-456")
    return TestClient(api.app)


def test_halaman_ui_dapat_dibuka(client):
    response = client.get("/")

    assert response.status_code == 200
    assert 'id="api-key"' in response.text
    assert 'id="previous-page"' in response.text
    assert 'id="next-page"' in response.text
    assert 'id="explain-button"' in response.text
    assert 'id="role-label"' in response.text
    assert 'id="all-items-tab"' in response.text
    assert "stok saat ini dan lead time adalah asumsi" in response.text.lower()


def test_server_mengembalikan_peran_berdasarkan_api_key(client):
    staf = client.get(
        "/auth/me",
        headers={"X-API-Key": "staf-uji-456"},
    )
    admin = client.get(
        "/auth/me",
        headers={"X-API-Key": "admin-uji-123"},
    )

    assert staf.status_code == 200
    assert staf.json() == {"peran": "staf"}
    assert admin.status_code == 200
    assert admin.json() == {"peran": "admin"}


def test_tanpa_api_key_ditolak(client):
    response = client.get("/rekomendasi/pesan")

    assert response.status_code == 401


def test_api_key_salah_ditolak(client):
    response = client.get(
        "/rekomendasi/pesan",
        headers={"X-API-Key": "kunci-salah"},
    )

    assert response.status_code == 401


def test_staf_dapat_melihat_daftar_pesan_dan_detail_pesan(client):
    headers = {"X-API-Key": "staf-uji-456"}

    daftar = client.get("/rekomendasi/pesan", headers=headers)
    detail = client.get("/rekomendasi/ITEM-PESAN", headers=headers)

    assert daftar.status_code == 200
    assert daftar.json()["jumlah"] == 2
    assert daftar.json()["per_halaman"] == 20
    assert len(daftar.json()["data"]) == 2
    assert daftar.json()["data"][0]["StockCode"] == "ITEM-PESAN"
    assert daftar.json()["data"][0]["Nama_barang"] == "Barang perlu dipesan"
    assert detail.status_code == 200
    assert detail.json()["Status"] == "PESAN"
    assert detail.json()["Nama_barang"] == "Barang perlu dipesan"


def test_admin_dapat_melihat_detail_produk_aman(client):
    response = client.get(
        "/rekomendasi/ITEM-AMAN",
        headers={"X-API-Key": "admin-uji-123"},
    )

    assert response.status_code == 200
    assert response.json()["Status"] == "AMAN"


def test_admin_dapat_melihat_semua_barang_dengan_kedua_status(client):
    response = client.get(
        "/admin/rekomendasi",
        headers={"X-API-Key": "admin-uji-123"},
    )

    assert response.status_code == 200
    assert response.json()["jumlah"] == 3
    assert response.json()["per_halaman"] == 20
    assert {barang["Status"] for barang in response.json()["data"]} == {
        "PESAN",
        "AMAN",
    }


def test_staf_tidak_dapat_mengakses_semua_barang_melalui_api(client):
    response = client.get(
        "/admin/rekomendasi",
        headers={"X-API-Key": "staf-uji-456"},
    )

    assert response.status_code == 403


def test_daftar_semua_barang_admin_dibagi_20_per_halaman(
    client, tmp_path, monkeypatch
):
    data = [
        {
            "StockCode": f"SKU-{indeks:02}",
            "Status": "PESAN" if indeks % 2 == 0 else "AMAN",
            "Reorder_point_unit": 100 + indeks,
            "Stok_saat_ini_asumsi_unit": 20,
        }
        for indeks in range(22)
    ]
    file_rekomendasi = tmp_path / "semua-rekomendasi.csv"
    pd.DataFrame(data).to_csv(file_rekomendasi, index=False)
    monkeypatch.setattr(api, "FILE_REKOMENDASI", file_rekomendasi)
    monkeypatch.setattr(
        api,
        "baca_nama_barang",
        lambda: {item["StockCode"]: item["StockCode"] for item in data},
    )
    headers = {"X-API-Key": "admin-uji-123"}

    halaman_1 = client.get("/admin/rekomendasi?halaman=1", headers=headers).json()
    halaman_2 = client.get("/admin/rekomendasi?halaman=2", headers=headers).json()

    assert halaman_1["jumlah"] == 22
    assert halaman_2["jumlah"] == 22
    assert halaman_1["per_halaman"] == 20
    assert len(halaman_1["data"]) == 20
    assert len(halaman_2["data"]) == 2
    assert halaman_1["data"][0]["StockCode"] == "SKU-00"
    assert halaman_2["data"][1]["StockCode"] == "SKU-21"
    assert {item["Status"] for item in halaman_1["data"]} == {"PESAN", "AMAN"}


def test_staf_tidak_dapat_melihat_detail_produk_aman(client):
    response = client.get(
        "/rekomendasi/ITEM-AMAN",
        headers={"X-API-Key": "staf-uji-456"},
    )

    assert response.status_code == 403


def test_staf_tidak_dapat_meminta_penjelasan_produk_aman(client):
    response = client.post(
        "/rekomendasi/ITEM-AMAN/penjelasan",
        headers={"X-API-Key": "staf-uji-456"},
    )

    assert response.status_code == 403


@pytest.mark.parametrize(
    ("stock_code", "api_key", "angka", "alasan"),
    [
        ("ITEM-PESAN", "staf-uji-456", ("2", "14", "7"), "stok kurang dari"),
        (
            "ITEM-SAFETY",
            "staf-uji-456",
            ("1,23", "8,64", "10"),
            "masih pada atau di bawah reorder point",
        ),
        ("ITEM-AMAN", "admin-uji-123", ("0,5", "3,5", "20"), "stok di atas reorder point"),
    ],
)
def test_template_menjelaskan_tiga_kasus_tanpa_ollama(
    client, monkeypatch, stock_code, api_key, angka, alasan
):
    def ollama_mati(*args, **kwargs):
        raise urllib.error.URLError("Ollama tidak tersedia")

    monkeypatch.setattr(api.urllib.request, "urlopen", ollama_mati)
    response = client.post(
        f"/rekomendasi/{stock_code}/penjelasan",
        headers={"X-API-Key": api_key},
    )

    assert response.status_code == 200
    assert response.json()["sumber"] == "Template"
    kalimat = response.json()["penjelasan"]
    assert all(angka in kalimat for angka in angka)
    assert alasan in kalimat


def test_penjelasan_memakai_template_jika_ai_menambah_angka(client, monkeypatch):
    class ResponsOllama:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({"response": "Stok perlu dinaikkan menjadi 999 unit."}).encode()

    monkeypatch.setattr(
        api.urllib.request,
        "urlopen",
        lambda *args, **kwargs: ResponsOllama(),
    )
    response = client.post(
        "/rekomendasi/ITEM-PESAN/penjelasan",
        headers={"X-API-Key": "admin-uji-123"},
    )

    assert response.status_code == 200
    assert response.json()["sumber"] == "Template"
    assert "999" not in response.json()["penjelasan"]


def test_penjelasan_ai_diterima_jika_tidak_menambah_angka(client, monkeypatch):
    class ResponsOllama:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(
                {
                    "response": (
                        "Rata-rata penjualan 2 unit per hari. Kebutuhan 14 unit "
                        "dan stok 7 unit; stok kurang dari kebutuhan selama lead time."
                    )
                }
            ).encode()

    monkeypatch.setattr(
        api.urllib.request,
        "urlopen",
        lambda *args, **kwargs: ResponsOllama(),
    )
    response = client.post(
        "/rekomendasi/ITEM-PESAN/penjelasan",
        headers={"X-API-Key": "admin-uji-123"},
    )

    assert response.status_code == 200
    assert response.json()["sumber"] == "AI"
    assert response.json()["Status"] == "PESAN"


def test_penjelasan_ai_menolak_angka_dengan_urutan_tertukar(client, monkeypatch):
    class ResponsOllama:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(
                {
                    "response": (
                        "Rata-rata penjualan 14 unit per hari. Kebutuhan 2 unit "
                        "dan stok 7 unit; stok kurang dari kebutuhan selama lead time."
                    )
                }
            ).encode()

    monkeypatch.setattr(
        api.urllib.request,
        "urlopen",
        lambda *args, **kwargs: ResponsOllama(),
    )
    response = client.post(
        "/rekomendasi/ITEM-PESAN/penjelasan",
        headers={"X-API-Key": "admin-uji-123"},
    )

    assert response.status_code == 200
    assert response.json()["sumber"] == "Template"


def test_penjelasan_ai_menolak_klausa_yang_mengubah_makna(client, monkeypatch):
    class ResponsOllama:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(
                {
                    "response": (
                        "Rata-rata penjualan 2 unit per hari. Kebutuhan 14 unit "
                        "dan stok 7 unit; stok tidak kurang dari kebutuhan selama lead time."
                    )
                }
            ).encode()

    monkeypatch.setattr(
        api.urllib.request,
        "urlopen",
        lambda *args, **kwargs: ResponsOllama(),
    )
    response = client.post(
        "/rekomendasi/ITEM-PESAN/penjelasan",
        headers={"X-API-Key": "admin-uji-123"},
    )

    assert response.status_code == 200
    assert response.json()["sumber"] == "Template"


def test_penjelasan_ai_membuang_pembuka_berikut_yang_diakhiri_titik_dua(
    client, monkeypatch
):
    class ResponsOllama:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(
                {
                    "response": (
                        "Berikut adalah penjelasan:\n\n"
                        "Rata-rata penjualan 2 unit per hari. Kebutuhan 14 unit "
                        "dan stok 7 unit; stok kurang dari kebutuhan selama lead time."
                    )
                }
            ).encode()

    monkeypatch.setattr(
        api.urllib.request,
        "urlopen",
        lambda *args, **kwargs: ResponsOllama(),
    )
    response = client.post(
        "/rekomendasi/ITEM-PESAN/penjelasan",
        headers={"X-API-Key": "admin-uji-123"},
    )

    assert response.status_code == 200
    assert response.json()["sumber"] == "AI"
    assert response.json()["penjelasan"].startswith("Rata-rata penjualan")


def test_penjelasan_ai_tetap_menolak_angka_salah_setelah_pembuka_dibuang(
    client, monkeypatch
):
    class ResponsOllama:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(
                {
                    "response": (
                        "Berikut adalah penjelasan:\n\n"
                        "Rata-rata penjualan 2 unit per hari. Kebutuhan 999 unit "
                        "dan stok 7 unit; stok kurang dari kebutuhan selama lead time."
                    )
                }
            ).encode()

    monkeypatch.setattr(
        api.urllib.request,
        "urlopen",
        lambda *args, **kwargs: ResponsOllama(),
    )
    response = client.post(
        "/rekomendasi/ITEM-PESAN/penjelasan",
        headers={"X-API-Key": "admin-uji-123"},
    )

    assert response.status_code == 200
    assert response.json()["sumber"] == "Template"
    assert "999" not in response.json()["penjelasan"]


def test_penjelasan_ai_memakai_template_jika_menghilangkan_alasan(
    client, monkeypatch
):
    class ResponsOllama:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(
                {
                    "response": (
                        "Rata-rata penjualan 2 unit per hari. "
                        "Kebutuhan 14 unit dan stok 7 unit."
                    )
                }
            ).encode()

    monkeypatch.setattr(
        api.urllib.request,
        "urlopen",
        lambda *args, **kwargs: ResponsOllama(),
    )
    response = client.post(
        "/rekomendasi/ITEM-PESAN/penjelasan",
        headers={"X-API-Key": "admin-uji-123"},
    )

    assert response.status_code == 200
    assert response.json()["sumber"] == "Template"
    assert "stok kurang dari kebutuhan selama lead time" in response.json()["penjelasan"]


def test_penjelasan_ai_memakai_template_jika_menghilangkan_angka_wajib(
    client, monkeypatch
):
    class ResponsOllama:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(
                {
                    "response": (
                        "Rata-rata penjualan 2 unit per hari. "
                        "Stok 7 unit masih kurang untuk lead time."
                    )
                }
            ).encode()

    monkeypatch.setattr(
        api.urllib.request,
        "urlopen",
        lambda *args, **kwargs: ResponsOllama(),
    )
    response = client.post(
        "/rekomendasi/ITEM-PESAN/penjelasan",
        headers={"X-API-Key": "admin-uji-123"},
    )

    assert response.status_code == 200
    assert response.json()["sumber"] == "Template"
    assert "14 unit" in response.json()["penjelasan"]


def test_daftar_pesan_diurutkan_dan_dibagi_20_per_halaman(
    client, tmp_path, monkeypatch
):
    data = [
        {
            "StockCode": f"SKU-{indeks:02}",
            "Status": "PESAN",
            "Reorder_point_unit": 100 + indeks,
            "Stok_saat_ini_asumsi_unit": 20,
        }
        for indeks in range(22)
    ]
    data.append(
        {
            "StockCode": "SKU-AMAN",
            "Status": "AMAN",
            "Reorder_point_unit": 1000,
            "Stok_saat_ini_asumsi_unit": 0,
        }
    )
    file_rekomendasi = tmp_path / "rekomendasi-banyak.csv"
    pd.DataFrame(data).to_csv(file_rekomendasi, index=False)
    monkeypatch.setattr(api, "FILE_REKOMENDASI", file_rekomendasi)
    monkeypatch.setattr(
        api,
        "baca_nama_barang",
        lambda: {item["StockCode"]: item["StockCode"] for item in data},
    )
    headers = {"X-API-Key": "staf-uji-456"}

    halaman_1 = client.get("/rekomendasi/pesan?halaman=1", headers=headers).json()
    halaman_2 = client.get("/rekomendasi/pesan?halaman=2", headers=headers).json()

    assert halaman_1["jumlah"] == 22
    assert halaman_2["jumlah"] == 22
    assert halaman_1["per_halaman"] == 20
    assert len(halaman_1["data"]) == 20
    assert len(halaman_2["data"]) == 2
    assert halaman_1["data"][0]["StockCode"] == "SKU-21"
    assert halaman_2["data"][0]["StockCode"] == "SKU-01"
    assert halaman_2["data"][1]["StockCode"] == "SKU-00"
