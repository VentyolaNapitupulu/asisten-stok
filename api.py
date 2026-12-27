import hmac
import json
import os
import re
import urllib.error
import urllib.request
from collections import Counter
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import lru_cache
from pathlib import Path

import pandas as pd
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.staticfiles import StaticFiles


FOLDER_PROYEK = Path(__file__).resolve().parent
FILE_REKOMENDASI = FOLDER_PROYEK / "data" / "rekomendasi_stok.csv"
FILE_BERSIH = FOLDER_PROYEK / "data" / "bersih.csv"
FOLDER_UI = FOLDER_PROYEK / "static"
JUMLAH_PER_HALAMAN = 20
URL_OLLAMA = os.getenv(
    "OLLAMA_URL",
    "http://127.0.0.1:11434/api/generate",
)
MODEL_OLLAMA = "llama3.2"

app = FastAPI(title="API Rekomendasi Stok")


def autentikasi(x_api_key: str | None = Header(default=None, alias="X-API-Key")):
    kunci_admin = os.getenv("KUNCI_ADMIN")
    kunci_staf = os.getenv("KUNCI_STAF")
    if not kunci_admin or not kunci_staf or kunci_admin == kunci_staf:
        raise HTTPException(
            status_code=500,
            detail="KUNCI_ADMIN dan KUNCI_STAF harus disetel dengan nilai berbeda.",
        )
    if x_api_key is None:
        raise HTTPException(status_code=401, detail="API key diperlukan.")
    if hmac.compare_digest(x_api_key.encode(), kunci_admin.encode()):
        return "admin"
    if hmac.compare_digest(x_api_key.encode(), kunci_staf.encode()):
        return "staf"
    raise HTTPException(status_code=401, detail="API key tidak valid.")


def baca_rekomendasi():
    if not FILE_REKOMENDASI.exists():
        raise HTTPException(status_code=503, detail="File rekomendasi stok belum tersedia.")
    return pd.read_csv(FILE_REKOMENDASI, dtype={"StockCode": "string"})


@lru_cache(maxsize=1)
def baca_nama_barang():
    if not FILE_BERSIH.exists():
        raise HTTPException(status_code=503, detail="File data bersih belum tersedia.")
    df = pd.read_csv(
        FILE_BERSIH,
        usecols=["StockCode", "Description"],
        dtype={"StockCode": "string"},
        encoding="utf-8-sig",
    )
    df = df.dropna(subset=["Description"])
    df["Description"] = df["Description"].astype(str).str.strip()
    df = df[df["Description"].ne("")]
    jumlah = (
        df.groupby(["StockCode", "Description"])
        .size()
        .rename("Jumlah")
        .reset_index()
    )
    nama = (
        jumlah.sort_values(
            ["StockCode", "Jumlah", "Description"],
            ascending=[True, False, True],
        )
        .drop_duplicates("StockCode")
    )
    return dict(zip(nama["StockCode"], nama["Description"]))


def buat_halaman(df, halaman):
    jumlah = len(df)
    awal = (halaman - 1) * JUMLAH_PER_HALAMAN
    df = df.iloc[awal : awal + JUMLAH_PER_HALAMAN].copy()
    df["Nama_barang"] = df["StockCode"].map(baca_nama_barang())
    if df["Nama_barang"].isna().any():
        raise HTTPException(
            status_code=503,
            detail="Nama barang tidak ditemukan untuk sebagian StockCode.",
        )
    return {
        "jumlah": jumlah,
        "halaman": halaman,
        "per_halaman": JUMLAH_PER_HALAMAN,
        "data": df.to_dict(orient="records"),
    }


@app.get("/auth/me")
def identitas(peran: str = Depends(autentikasi)):
    return {"peran": peran}


@app.get("/rekomendasi/pesan")
def daftar_pesan(
    halaman: int = Query(default=1, ge=1),
    peran: str = Depends(autentikasi),
):
    df = baca_rekomendasi()
    df = df[df["Status"] == "PESAN"]
    df = df.copy()
    df["_selisih_stok"] = (
        df["Reorder_point_unit"] - df["Stok_saat_ini_asumsi_unit"]
    )
    df = df.sort_values(
        ["_selisih_stok", "StockCode"],
        ascending=[False, True],
        kind="stable",
    )
    return buat_halaman(df.drop(columns="_selisih_stok"), halaman)


@app.get("/admin/rekomendasi")
def daftar_semua(
    halaman: int = Query(default=1, ge=1),
    peran: str = Depends(autentikasi),
):
    if peran != "admin":
        raise HTTPException(
            status_code=403,
            detail="Hanya Admin yang dapat melihat semua barang.",
        )
    df = baca_rekomendasi().sort_values(
        "StockCode",
        ascending=True,
        kind="stable",
    )
    return buat_halaman(df, halaman)


@app.get("/rekomendasi/{stock_code}")
def detail_rekomendasi(stock_code: str, peran: str = Depends(autentikasi)):
    df = baca_rekomendasi()
    cocok = df[df["StockCode"] == stock_code]
    if cocok.empty:
        raise HTTPException(status_code=404, detail="StockCode tidak ditemukan.")

    hasil = cocok.iloc[0].to_dict()
    if peran == "staf" and hasil["Status"] != "PESAN":
        raise HTTPException(
            status_code=403,
            detail="Staf hanya dapat melihat detail produk berstatus PESAN.",
        )
    hasil["Nama_barang"] = baca_nama_barang().get(stock_code)
    if hasil["Nama_barang"] is None:
        raise HTTPException(status_code=503, detail="Nama barang tidak ditemukan untuk StockCode ini.")
    return hasil


def format_angka(nilai):
    bulat = Decimal(str(nilai)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{bulat:f}".rstrip("0").rstrip(".").replace(".", ",")


def buat_kalimat_template(barang):
    rata_harian = Decimal(str(barang["Rata_rata_penjualan_harian_unit"]))
    lead_time = Decimal(str(barang["Lead_time_asumsi_hari"]))
    stok = Decimal(str(barang["Stok_saat_ini_asumsi_unit"]))
    reorder_point = Decimal(str(barang["Reorder_point_unit"]))
    kebutuhan_lead_time = rata_harian * lead_time

    rata_tampil = format_angka(rata_harian)
    kebutuhan_tampil = format_angka(kebutuhan_lead_time)
    stok_tampil = format_angka(stok)
    if stok < kebutuhan_lead_time:
        alasan = "stok_kurang_lead_time"
        kalimat = (
            f"Rata-rata penjualan adalah {rata_tampil} unit per hari. "
            f"Selama menunggu pasokan dibutuhkan {kebutuhan_tampil} unit, "
            f"tetapi stok hanya {stok_tampil} unit; stok kurang dari kebutuhan "
            "selama lead time."
        )
        return kalimat, alasan, kalimat.rsplit("; ", 1)[1].rstrip(".")
    if barang["Status"] == "PESAN" and stok <= reorder_point:
        alasan = "stok_cukup_safety_stock"
        kalimat = (
            f"Rata-rata penjualan adalah {rata_tampil} unit per hari. "
            f"Selama menunggu pasokan dibutuhkan {kebutuhan_tampil} unit dan "
            f"stok tersedia {stok_tampil} unit; stok cukup untuk lead time, "
            "tetapi masih pada atau di bawah reorder point yang mencakup safety stock."
        )
        return kalimat, alasan, kalimat.rsplit("; ", 1)[1].rstrip(".")
    if barang["Status"] == "AMAN" and stok > reorder_point:
        alasan = "aman_di_atas_reorder_point"
        kalimat = (
            f"Rata-rata penjualan adalah {rata_tampil} unit per hari. "
            f"Selama menunggu pasokan dibutuhkan {kebutuhan_tampil} unit dan "
            f"stok tersedia {stok_tampil} unit; stok di atas reorder point, "
            "sehingga statusnya AMAN."
        )
        return kalimat, alasan, kalimat.rsplit("; ", 1)[1].rstrip(".")
    raise HTTPException(
        status_code=503,
        detail="Status rekomendasi tidak sesuai dengan stok dan reorder point.",
    )


def angka_di_teks(teks):
    return re.findall(r"(?<![\w])\d+(?:[.,]\d+)*(?![\w])", teks)


def angka_dikenal(nilai):
    try:
        return Decimal(str(nilai).replace(",", "."))
    except InvalidOperation:
        return None


def buat_penjelasan_ai(kalimat_sumber, alasan_wajib, klausa_alasan_wajib):
    prompt = (
        "Jawab hanya dengan tepat dua kalimat sederhana untuk pemilik toko. "
        "Jangan menulis pembuka, pengantar, judul, atau komentar apa pun. "
        "Rapikan kalimat sumber. Kalimat pertama wajib menyebut rata-rata penjualan "
        "per hari dan angkanya. Kalimat kedua wajib menyebut kebutuhan selama "
        "menunggu dan angkanya, stok dan angkanya, serta alasan. Pertahankan "
        "semua angka persis. Jangan hilangkan alasan atau mengubah perbandingan "
        "yang ditentukan kode. Klausa alasan wajib yang dibuat kode harus "
        "disalin persis dan tetap menjadi bagian kalimat kedua: "
        f"{klausa_alasan_wajib}. Keluarkan hanya dua kalimat tanpa pengantar. "
        "Jangan menambah alasan, fakta, status, atau saran; jangan menghitung. "
        "Kode sudah menentukan alasannya. Tugasmu hanya merapikan kalimat. "
        f"Kalimat sumber: {kalimat_sumber}"
    )
    permintaan = urllib.request.Request(
        URL_OLLAMA,
        data=json.dumps(
            {
                "model": MODEL_OLLAMA,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0},
            }
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(permintaan, timeout=30) as response:
            hasil = json.loads(response.read().decode("utf-8"))
    except (
        urllib.error.URLError,
        TimeoutError,
        OSError,
        json.JSONDecodeError,
        UnicodeDecodeError,
    ):
        return None

    if not isinstance(hasil, dict) or not isinstance(hasil.get("response"), str):
        return None
    kalimat = hasil["response"].strip()
    baris = kalimat.splitlines()
    if (
        len(baris) > 1
        and baris[0].startswith("Berikut")
        and baris[0].rstrip().endswith(":")
    ):
        kalimat = "\n".join(baris[1:]).strip()
    if not kalimat:
        return None
    jumlah_kalimat = len(re.findall(r"[.!?](?=\s|$|[\"'”’])", kalimat))
    teks_lower = kalimat.casefold()
    if alasan_wajib == "stok_kurang_lead_time":
        alasan_dipertahankan = (
            "stok" in teks_lower
            and "kebutuhan" in teks_lower
            and ("kurang" in teks_lower or "tidak cukup" in teks_lower)
            and ("lead time" in teks_lower or "menunggu" in teks_lower)
        )
    elif alasan_wajib == "stok_cukup_safety_stock":
        alasan_dipertahankan = (
            "stok" in teks_lower
            and "reorder point" in teks_lower
            and ("safety stock" in teks_lower or "stok pengaman" in teks_lower)
            and "cukup" in teks_lower
            and any(
                pembanding in teks_lower
                for pembanding in ("di bawah", "sama dengan", "belum mencapai")
            )
        )
    else:
        alasan_dipertahankan = (
            "stok" in teks_lower
            and "reorder point" in teks_lower
            and "aman" in teks_lower
            and any(
                pembanding in teks_lower
                for pembanding in ("di atas", "lebih tinggi", "melebihi")
            )
        )
    if (
        jumlah_kalimat != 2
        or "\n" in kalimat
        or ":" in kalimat
        or not alasan_dipertahankan
        or re.search(
            r"\b(?:sebaiknya|seharusnya|disarankan|sarankan|saran|cobalah|segera|"
            r"pertimbangkan|jangan|harus|perlu)\b",
            kalimat,
            flags=re.IGNORECASE,
        )
    ):
        return None

    angka_sumber = Counter(
        angka_dikenal(nilai) for nilai in angka_di_teks(kalimat_sumber)
    )
    angka_jawaban = Counter(
        angka_dikenal(nilai) for nilai in angka_di_teks(kalimat)
    )
    if any(angka_jawaban[angka] < jumlah for angka, jumlah in angka_sumber.items()):
        return None
    angka_di_data = set(angka_sumber)
    angka_di_data.discard(None)
    if any(
        angka_dikenal(angka) not in angka_di_data
        for angka in angka_di_teks(kalimat)
    ):
        return None
    return kalimat


@app.post("/rekomendasi/{stock_code}/penjelasan")
def penjelasan_rekomendasi(
    stock_code: str,
    peran: str = Depends(autentikasi),
):
    barang = detail_rekomendasi(stock_code, peran)
    template, alasan, klausa_alasan = buat_kalimat_template(barang)
    penjelasan = buat_penjelasan_ai(template, alasan, klausa_alasan)
    return {
        "StockCode": barang["StockCode"],
        "Status": barang["Status"],
        "penjelasan": penjelasan or template,
        "sumber": "AI" if penjelasan else "Template",
    }


app.mount("/", StaticFiles(directory=FOLDER_UI, html=True), name="ui")
