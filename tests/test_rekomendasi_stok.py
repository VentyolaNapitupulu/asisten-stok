import math

import pandas as pd
import pytest

from data.rekomendasi_stok import hitung_rekomendasi


def buat_penjualan(jumlah_harian):
    return pd.DataFrame(
        {
            "StockCode": "SKU-1",
            "Tanggal": pd.date_range("2024-01-01", periods=len(jumlah_harian)),
            "Penjualan": jumlah_harian,
        }
    )


def buat_asumsi(stok, lead_time=7):
    return pd.DataFrame(
        {
            "StockCode": ["SKU-1"],
            "Stok_saat_ini_asumsi_unit": [stok],
            "Lead_time_asumsi_hari": [lead_time],
            "Keterangan": ["Asumsi tes"],
        }
    )


def rekomendasi_pertama(penjualan, stok, lead_time=7):
    hasil, _, _ = hitung_rekomendasi(penjualan, buat_asumsi(stok, lead_time))
    return hasil.iloc[0]


def test_penjualan_konstan_sepuluh_per_hari():
    hasil = rekomendasi_pertama(buat_penjualan([10] * 90), stok=60)

    assert hasil["Rata_rata_penjualan_harian_unit"] == pytest.approx(10)
    assert hasil["Stdev_penjualan_harian_unit"] == pytest.approx(0)
    assert hasil["Safety_stock_unit"] == pytest.approx(0)
    assert hasil["Reorder_point_unit"] == pytest.approx(70)
    assert hasil["Status"] == "PESAN"


def test_barang_baru_tidak_menghitung_hari_sebelum_penjualan_pertama():
    jumlah = [0] * 88 + [10, 0]
    hasil = rekomendasi_pertama(buat_penjualan(jumlah), stok=20)

    assert hasil["Hari_dihitung"] == 2
    assert hasil["Tanggal_mulai_perhitungan"] == pd.Timestamp("2024-03-29")
    assert hasil["Rata_rata_penjualan_harian_unit"] == pytest.approx(5)
    assert hasil["Stdev_penjualan_harian_unit"] == pytest.approx(math.sqrt(50))
    assert hasil["Safety_stock_unit"] == pytest.approx(1.65 * math.sqrt(350))
    assert hasil["Reorder_point_unit"] == pytest.approx(35 + 1.65 * math.sqrt(350))


def test_barang_lama_yang_jarang_laku_menghitung_nol_selama_90_hari():
    jumlah = [3] + [0] * 90
    jumlah[45] = 10
    hasil, tanggal_awal, _ = hitung_rekomendasi(
        buat_penjualan(jumlah), buat_asumsi(stok=20)
    )
    hasil = hasil.iloc[0]

    assert tanggal_awal == pd.Timestamp("2024-01-02")
    assert hasil["Tanggal_mulai_perhitungan"] == tanggal_awal
    assert hasil["Hari_dihitung"] == 90
    assert hasil["Rata_rata_penjualan_harian_unit"] == pytest.approx(10 / 90)


def test_stok_tepat_sama_dengan_reorder_point_status_pesan():
    hasil = rekomendasi_pertama(buat_penjualan([10] * 90), stok=70)

    assert hasil["Reorder_point_unit"] == pytest.approx(70)
    assert hasil["Stok_saat_ini_asumsi_unit"] == hasil["Reorder_point_unit"]
    assert hasil["Status"] == "PESAN"
