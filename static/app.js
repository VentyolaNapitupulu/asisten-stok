const apiKeyInput = document.querySelector("#api-key");
const message = document.querySelector("#message");
const recommendations = document.querySelector("#recommendations");
const detail = document.querySelector("#detail");
const totalCount = document.querySelector("#total-count");
const pageInfo = document.querySelector("#page-info");
const previousButton = document.querySelector("#previous-page");
const nextButton = document.querySelector("#next-page");
const explainButton = document.querySelector("#explain-button");
const explanationSource = document.querySelector("#explanation-source");
const explanationText = document.querySelector("#explanation-text");
const roleLabel = document.querySelector("#role-label");
const pesanTab = document.querySelector("#pesan-tab");
const allItemsTab = document.querySelector("#all-items-tab");
let halamanAktual = 1;
let stockCodeDetail = "";
let peranAktual = "";
let jenisDaftar = "pesan";
const numberFormat = new Intl.NumberFormat("id-ID", {
  maximumFractionDigits: 2,
});

function tampilkanPesan(teks, jenis = "") {
  message.textContent = teks;
  message.className = `message ${jenis}`;
}

async function ambilData(url, options = {}) {
  const apiKey = apiKeyInput.value.trim();
  if (!apiKey) {
    throw new Error("Masukkan API key terlebih dahulu.");
  }

  const response = await fetch(url, {
    headers: { "X-API-Key": apiKey },
    ...options,
  });
  const data = await response.json();

  if (response.status === 401) {
    throw new Error("API key salah atau tidak valid.");
  }
  if (response.status === 403) {
    const detailError = typeof data.detail === "string" ? data.detail : "";
    throw new Error(detailError || "Akses ditolak.");
  }
  if (response.status === 404) {
    throw new Error("StockCode tidak ditemukan.");
  }
  if (!response.ok) {
    const detailError =
      typeof data.detail === "string" ? data.detail : "";
    throw new Error(detailError || `Permintaan gagal (HTTP ${response.status}).`);
  }
  return data;
}

function tambahSel(baris, teks) {
  const sel = document.createElement("td");
  sel.textContent = teks;
  baris.append(sel);
}

async function muatDaftar(halaman = 1) {
  tampilkanPesan("");
  recommendations.replaceChildren();
  totalCount.textContent = "Jumlah total: belum dimuat.";
  pageInfo.textContent = "Halaman -";
  previousButton.disabled = true;
  nextButton.disabled = true;
  halamanAktual = halaman;
  tampilkanPesan("Memuat daftar...");
  try {
    const identitas = await ambilData("/auth/me");
    if (identitas.peran !== "admin" && identitas.peran !== "staf") {
      throw new Error("Peran API tidak dikenali.");
    }
    peranAktual = identitas.peran;
    roleLabel.textContent = `Peran: ${peranAktual === "admin" ? "Admin" : "Staf"}`;
    roleLabel.hidden = false;
    allItemsTab.hidden = peranAktual !== "admin";
    if (peranAktual !== "admin" && jenisDaftar === "semua") {
      pilihJenisDaftar("pesan");
      throw new Error("Hanya Admin yang dapat melihat semua barang.");
    }

    const url =
      jenisDaftar === "semua"
        ? `/admin/rekomendasi?halaman=${halaman}`
        : `/rekomendasi/pesan?halaman=${halaman}`;
    const hasil = await ambilData(url);
    for (const barang of hasil.data) {
      const baris = document.createElement("tr");
      tambahSel(baris, barang.Nama_barang);
      tambahSel(baris, barang.StockCode);
      tambahSel(baris, barang.Status);
      tambahSel(
        baris,
        `${numberFormat.format(barang.Stok_saat_ini_asumsi_unit)} unit`,
      );
      tambahSel(
        baris,
        `${numberFormat.format(barang.Reorder_point_unit)} unit`,
      );
      recommendations.append(baris);
    }
    const jumlahHalaman = Math.max(
      1,
      Math.ceil(hasil.jumlah / hasil.per_halaman),
    );
    halamanAktual = hasil.halaman;
    totalCount.textContent =
      `Jumlah total ${jenisDaftar === "semua" ? "barang" : "barang PESAN"}: ${numberFormat.format(hasil.jumlah)}.`;
    pageInfo.textContent = `Halaman ${hasil.halaman} dari ${jumlahHalaman}`;
    previousButton.disabled = halamanAktual <= 1;
    nextButton.disabled = halamanAktual >= jumlahHalaman;
    tampilkanPesan(
      hasil.jumlah === 0
        ? jenisDaftar === "semua"
          ? "Tidak ada barang."
          : "Tidak ada barang berstatus PESAN."
        : "",
      "success",
    );
  } catch (error) {
    tampilkanPesan(error.message, "error");
  }
}

function pilihJenisDaftar(jenis) {
  jenisDaftar = jenis;
  pesanTab.setAttribute("aria-selected", String(jenis === "pesan"));
  allItemsTab.setAttribute("aria-selected", String(jenis === "semua"));
  document.querySelector("#list-heading").textContent =
    jenis === "semua" ? "Semua barang" : "Barang berstatus PESAN";
}

function resetPeran() {
  peranAktual = "";
  roleLabel.hidden = true;
  allItemsTab.hidden = true;
  pilihJenisDaftar("pesan");
}

function tambahDetail(label, value) {
  const nama = document.createElement("dt");
  nama.textContent = label;
  const nilai = document.createElement("dd");
  nilai.textContent = value;
  detail.append(nama, nilai);
}

async function cariDetail() {
  tampilkanPesan("");
  detail.replaceChildren();
  detail.hidden = true;
  stockCodeDetail = "";
  explainButton.disabled = true;
  explanationSource.hidden = true;
  explanationText.hidden = true;
  const stockCode = document.querySelector("#stock-code").value.trim();
  if (!stockCode) {
    tampilkanPesan("Masukkan StockCode yang ingin dicari.", "error");
    return;
  }

  tampilkanPesan("Memuat detail...");
  try {
    const barang = await ambilData(
      `/rekomendasi/${encodeURIComponent(stockCode)}`,
    );
    tambahDetail("Nama barang", barang.Nama_barang);
    tambahDetail("StockCode", barang.StockCode);
    tambahDetail("Status", barang.Status);
    tambahDetail(
      "Stok saat ini (asumsi)",
      `${numberFormat.format(barang.Stok_saat_ini_asumsi_unit)} unit`,
    );
    tambahDetail(
      "Reorder point",
      `${numberFormat.format(barang.Reorder_point_unit)} unit`,
    );
    tambahDetail(
      "Safety stock",
      `${numberFormat.format(barang.Safety_stock_unit)} unit`,
    );
    tambahDetail(
      "Lead time (asumsi)",
      `${numberFormat.format(barang.Lead_time_asumsi_hari)} hari`,
    );
    detail.hidden = false;
    stockCodeDetail = barang.StockCode;
    explainButton.disabled = false;
    tampilkanPesan("Detail barang berhasil dimuat.", "success");
  } catch (error) {
    tampilkanPesan(error.message, "error");
  }
}

async function jelaskanDetail() {
  if (!stockCodeDetail) {
    return;
  }
  explainButton.disabled = true;
  explanationSource.hidden = true;
  explanationText.hidden = true;
  tampilkanPesan("Menyusun penjelasan...");
  try {
    const hasil = await ambilData(
      `/rekomendasi/${encodeURIComponent(stockCodeDetail)}/penjelasan`,
      { method: "POST" },
    );
    explanationText.textContent = hasil.penjelasan;
    explanationSource.textContent =
      hasil.sumber === "AI" ? "Sumber penjelasan: AI lokal (Ollama)." : "Sumber penjelasan: Template.";
    explanationText.hidden = false;
    explanationSource.hidden = false;
    tampilkanPesan("Penjelasan berhasil dibuat.", "success");
  } catch (error) {
    tampilkanPesan(error.message, "error");
  } finally {
    explainButton.disabled = false;
  }
}

document
  .querySelector("#load-button")
  .addEventListener("click", () => {
    pilihJenisDaftar("pesan");
    muatDaftar(1);
  });
pesanTab.addEventListener("click", () => {
  pilihJenisDaftar("pesan");
  muatDaftar(1);
});
allItemsTab.addEventListener("click", () => {
  if (peranAktual === "admin") {
    pilihJenisDaftar("semua");
    muatDaftar(1);
  }
});
apiKeyInput.addEventListener("input", resetPeran);
document.querySelector("#search-button").addEventListener("click", cariDetail);
explainButton.addEventListener("click", jelaskanDetail);
previousButton.addEventListener("click", () => muatDaftar(halamanAktual - 1));
nextButton.addEventListener("click", () => muatDaftar(halamanAktual + 1));
document.querySelector("#stock-code").addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    cariDetail();
  }
});
