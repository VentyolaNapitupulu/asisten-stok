from pathlib import Path

import pandas as pd


FOLDER_DATA = Path(__file__).resolve().parent
FILE_INPUT = FOLDER_DATA / "penjualan_harian.csv"
FILE_ASUMSI = FOLDER_DATA / "asumsi_stok.csv"
FILE_OUTPUT = FOLDER_DATA / "rekomendasi_stok.csv"

STOK_DEMO_UNIT = 20
LEAD_TIME_DEMO_HARI = 7


def hitung_rekomendasi(penjualan_harian, asumsi, hari_jendela=90):
    tanggal_akhir = penjualan_harian["Tanggal"].max()
    tanggal_awal = tanggal_akhir - pd.Timedelta(days=hari_jendela - 1)
    # Cari dari seluruh riwayat sebelum membatasi data ke jendela 90 hari.
    penjualan_pertama_seluruh_riwayat = (
        penjualan_harian.loc[penjualan_harian["Penjualan"] > 0]
        .groupby("StockCode")["Tanggal"]
        .min()
    )
    periode = penjualan_harian[
        penjualan_harian["Tanggal"].between(tanggal_awal, tanggal_akhir)
    ].copy()
    periode["Tanggal_pertama_jual"] = periode["StockCode"].map(
        penjualan_pertama_seluruh_riwayat
    )
    periode = periode[periode["Tanggal"] >= periode["Tanggal_pertama_jual"]]

    hasil = (
        periode.groupby("StockCode", as_index=False)
        .agg(
            Rata_rata_penjualan_harian_unit=("Penjualan", "mean"),
            Stdev_penjualan_harian_unit=("Penjualan", "std"),
            Hari_dihitung=("Penjualan", "size"),
        )
    )
    hasil["Stdev_penjualan_harian_unit"] = (
        hasil["Stdev_penjualan_harian_unit"].fillna(0)
    )
    hasil["Tanggal_mulai_perhitungan"] = hasil["StockCode"].map(
        penjualan_pertama_seluruh_riwayat
    )
    hasil["Tanggal_mulai_perhitungan"] = hasil["Tanggal_mulai_perhitungan"].where(
        hasil["Tanggal_mulai_perhitungan"] >= tanggal_awal,
        tanggal_awal,
    )
    hasil["Tanggal_akhir_perhitungan"] = tanggal_akhir
    hasil = hasil.merge(asumsi, on="StockCode", how="left", validate="one_to_one")

    hasil["Safety_stock_unit"] = (
        1.65
        * hasil["Stdev_penjualan_harian_unit"]
        * hasil["Lead_time_asumsi_hari"].pow(0.5)
    )
    hasil["Reorder_point_unit"] = (
        hasil["Rata_rata_penjualan_harian_unit"]
        * hasil["Lead_time_asumsi_hari"]
        + hasil["Safety_stock_unit"]
    )
    hasil["Status"] = "AMAN"
    pesan = hasil["Stok_saat_ini_asumsi_unit"] <= hasil["Reorder_point_unit"]
    hasil.loc[pesan, "Status"] = "PESAN"

    kolom_hasil = [
        "StockCode",
        "Tanggal_mulai_perhitungan",
        "Tanggal_akhir_perhitungan",
        "Hari_dihitung",
        "Rata_rata_penjualan_harian_unit",
        "Stdev_penjualan_harian_unit",
        "Safety_stock_unit",
        "Reorder_point_unit",
        "Stok_saat_ini_asumsi_unit",
        "Lead_time_asumsi_hari",
        "Status",
        "Keterangan",
    ]
    return hasil[kolom_hasil], tanggal_awal, tanggal_akhir


def main():
    df = pd.read_csv(
        FILE_INPUT,
        dtype={"StockCode": "string"},
        parse_dates=["Tanggal"],
        encoding="utf-8-sig",
    )

    if not FILE_ASUMSI.exists():
        pd.DataFrame(
            {
                "StockCode": df["StockCode"].drop_duplicates(),
                "Stok_saat_ini_asumsi_unit": STOK_DEMO_UNIT,
                "Lead_time_asumsi_hari": LEAD_TIME_DEMO_HARI,
                "Keterangan": "ASUMSI demo, bukan data sumber; dapat diubah per StockCode",
            }
        ).to_csv(FILE_ASUMSI, index=False, encoding="utf-8-sig")

    asumsi = pd.read_csv(FILE_ASUMSI, dtype={"StockCode": "string"}, encoding="utf-8-sig")
    if asumsi["StockCode"].duplicated().any():
        raise ValueError("StockCode duplikat di file asumsi_stok.csv.")
    kolom_asumsi = ["Stok_saat_ini_asumsi_unit", "Lead_time_asumsi_hari"]
    asumsi[kolom_asumsi] = asumsi[kolom_asumsi].apply(pd.to_numeric, errors="raise")
    if asumsi[kolom_asumsi].isna().any().any():
        raise ValueError("Nilai stok dan lead time di file asumsi tidak boleh kosong.")
    if (asumsi["Stok_saat_ini_asumsi_unit"] < 0).any():
        raise ValueError("Stok asumsi tidak boleh negatif.")
    if (asumsi["Lead_time_asumsi_hari"] <= 0).any():
        raise ValueError("Lead time asumsi harus lebih dari 0 hari.")

    kode_produk = df["StockCode"].drop_duplicates()
    kode_asumsi = asumsi["StockCode"]
    if not kode_produk.isin(kode_asumsi).all():
        raise ValueError("Ada StockCode yang belum memiliki asumsi stok dan lead time.")

    hasil, tanggal_awal, tanggal_akhir = hitung_rekomendasi(df, asumsi)
    hasil.to_csv(FILE_OUTPUT, index=False, encoding="utf-8-sig")

    print(f"Periode 90 hari: {tanggal_awal.date()} sampai {tanggal_akhir.date()}")
    print(f"Produk dihitung: {len(hasil)}")
    print(f"File asumsi: {FILE_ASUMSI}")
    print(f"File rekomendasi: {FILE_OUTPUT}")


if __name__ == "__main__":
    main()
