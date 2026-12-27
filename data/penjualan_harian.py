from pathlib import Path

import pandas as pd


FOLDER_DATA = Path(__file__).resolve().parent
FILE_INPUT = FOLDER_DATA / "bersih.csv"
FILE_OUTPUT = FOLDER_DATA / "penjualan_harian.csv"


def main():
    df = pd.read_csv(
        FILE_INPUT,
        usecols=["StockCode", "Quantity", "InvoiceDate"],
        dtype={"StockCode": "string"},
        parse_dates=["InvoiceDate"],
        encoding="utf-8-sig",
    )
    df["Tanggal"] = df["InvoiceDate"].dt.normalize()

    penjualan = (
        df.groupby(["StockCode", "Tanggal"], as_index=False)["Quantity"]
        .sum()
    )
    tanggal = pd.date_range(df["Tanggal"].min(), df["Tanggal"].max(), freq="D")
    indeks = pd.MultiIndex.from_product(
        [penjualan["StockCode"].unique(), tanggal],
        names=["StockCode", "Tanggal"],
    )
    penjualan = (
        penjualan.set_index(["StockCode", "Tanggal"])["Quantity"]
        .reindex(indeks, fill_value=0)
        .rename("Penjualan")
        .reset_index()
    )

    penjualan.to_csv(FILE_OUTPUT, index=False, encoding="utf-8-sig")
    print(f"Produk: {penjualan['StockCode'].nunique()}")
    print(f"Rentang tanggal: {tanggal.min().date()} sampai {tanggal.max().date()}")
    print(f"Baris produk-hari: {len(penjualan)}")
    print(f"File hasil: {FILE_OUTPUT}")


if __name__ == "__main__":
    main()
