# Panduan Deploy Produksi VPS (Multi-App Co-Hosted)

Konfigurasi produksi (`docker-compose.prod.yml`) dirancang agar dapat berjalan berdampingan secara aman dengan aplikasi lain (mis. `disajaya` yang sudah memegang port `80/443` lewat Caddy) tanpa bentrok port:

- Container `api` (Python 3.12 non-root, `no-new-privileges:true`) **tidak diekspos ke publik** — hanya diakses secara internal melalui jaringan bridge `lex_rag_net`.
- Container `web` (Nginx unprivileged non-root) mem-proxy `/api/*`, `/livez`, `/readyz` ke `api:8000` dan hanya bind ke `127.0.0.1:${WEB_PORT:-5175}` (atau IP host jika dibutuhkan sebelum domain aktif).
- Data indeks LightRAG, vektor multimodal, dan citra halaman scan disimpan di volume persisten `lex_rag_storage`.

## Langkah Deploy di VPS

```bash
# 1. Buat .env produksi (jangan pernah commit ke Git)
cp .env.example .env
# Isi GEMINI_API_KEY (atau LOCAL_LLM_*), WEB_PORT=5175, CORS_ORIGINS=https://domain-anda.com

# 2. Build & jalankan di latar belakang
docker compose -f docker-compose.prod.yml up -d --build

# 3. Verifikasi kesehatan layanan
docker compose -f docker-compose.prod.yml ps
curl -fsS http://127.0.0.1:5175/readyz
```

## Menambahkan Domain Custom + Auto-HTTPS (Caddy)

1. Arahkan DNS **A record** domain/subdomain baru (mis. `lex.disajaya.my.id` atau domain lain) ke IP publik VPS.
2. Tambahkan blok dari `deploy/caddy-site-snippet.Caddyfile` ke Caddy reverse proxy VPS lalu reload Caddy.
3. Perbarui `CORS_ORIGINS=https://<domain-baru>` di `.env` dan jalankan `docker compose -f docker-compose.prod.yml up -d api`.
