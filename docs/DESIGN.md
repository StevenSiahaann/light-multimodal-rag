# DESIGN.md: Meja Baca JDIH — Editorial Legal RAG Studio

> Arah desain antarmuka untuk **Light Multimodal RAG**, mengadaptasi motif permukaan solid hangat dari `toko-berkah` (*Tonal Studio & Garis Buku Rapi*) untuk pembacaan dan verifikasi dokumen hukum Indonesia hasil pemindaian (*scanned legal PDFs*).

## Identitas & Karakter Visual
Analis hukum dan peneliti kebijakan membaca naskah peraturan panjang sambil mencocokkan teks Pasal/Ayat terhadap bukti fisik halaman hasil scan (Lambang Garuda, kop Presiden RI, tabel lampiran, tanda tangan pejabat, dan cap basah pengundangan).

- **100% Solid Opaque Surfaces (Anti-Glassmorphism):** Nol `backdrop-blur`, nol panel transparan beropasitas rendah, dan nol gradasi neon generik.
- **Tonal Surface Layering:**
  - `--surface-canvas` (`#FAFAF8`): Kertas studio hangat untuk ruang kerja utama.
  - `--surface-sheet` (`#FFFFFF`): Lembar kartu kutipan pasal, jawaban RAG, dan tabel dokumen.
  - `--surface-well` (`#F2F1EC`): Cekungan meja baca (*document well*) untuk menempatkan citra scan halaman PDF asli dan perbandingan OCR.
  - `--surface-rail` (`#171C1B`): Rel navigasi kiri berkarakter tinta arsip gelap dengan kontras tinggi.
- **Satu Aksen Sengaja (*Deep Craft Teal*):** `#0F6B63` (`--accent-hover: #0B554E`) khusus untuk aksi utama (*Kirim Pertanyaan*, *Ingest Perpres 76/2013*, status navigasi aktif, dan kotak sorot *bounding-box* bukti visual).
- **Fisika Tombol Taktil:** Bayangan tegas tanpa kabur (`0 2px 0 0 #0B2926`) yang menekan turun secara fisik (`translateY(2px)`) saat diklik.

## Tipografi Tiga-Lapis
- **Instrument Serif** (`--font-editorial`): Judul Peraturan Presiden, tajuk halaman, dan nomor Pasal utama.
- **Geist** (`--font-sans`): Teks antarmuka, uraian analisis hukum, dan deskripsi atribut visual.
- **Geist Mono** (`--font-mono`, `tabular-nums`): Nomor halaman scan (`HAL. 01/14`), skor kemiripan, skor derau OCR (`0.420`), koordinat *bounding-box*, dan latensi (`ms`).

