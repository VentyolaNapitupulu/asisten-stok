from pathlib import Path

import pandas as pd


FOLDER_DATA = Path(__file__).resolve().parent
FILE_INPUT = FOLDER_DATA / "online_retail_II.xlsx"
FILE_OUTPUT = FOLDER_DATA / "bersih.csv"

# Kode berikut sudah dikonfirmasi untuk dibuang, termasuk TEST001 dan TEST002.
KODE_NON_BARANG = {
    "ADJUST", "ADJUST2", "AMAZONFEE", "B", "BANK CHARGES", "C2",
    "D", "DOT", "M", "POST", "S", "m", "TEST001", "TEST002",
    "gift_0001_10", "gift_0001_20", "gift_0001_30", "gift_0001_40",
    "gift_0001_50", "gift_0001_70", "gift_0001_80",
}


def main():
    df = pd.read_excel(FILE_INPUT, sheet_name=0)
    df = df[~df["Invoice"].astype(str).str.startswith("C")]
    df = df[df["Quantity"] > 0]

    deskripsi = df["Description"]
    df = df[deskripsi.notna() & deskripsi.astype(str).str.strip().ne("")]
    df = df[~df["StockCode"].isin(KODE_NON_BARANG)]

    df.to_csv(FILE_OUTPUT, index=False, encoding="utf-8-sig")
    print(f"Jumlah baris akhir: {len(df)}")
    print(f"File hasil: {FILE_OUTPUT}")


if __name__ == "__main__":
    main()
