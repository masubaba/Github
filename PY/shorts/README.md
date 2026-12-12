# YouTube Shorts üretici

Senaryo (YAML) → seslendirme (Piper / Windows SAPI) → stok video (Pexels) → 9:16 video (ffmpeg, altyazılı) → YouTube'a **private** yükleme.
Tüm araçlar ücretsiz. Kanal konusundan bağımsızdır.

## Hızlı başlangıç

```powershell
cd C:\WORKS\PY\shorts
C:\WORKS\.venv\bin\python.exe -m pip install -r requirements.txt
copy .env.example .env      # sonra anahtarları doldur
C:\WORKS\.venv\bin\python.exe main.py check
C:\WORKS\.venv\bin\python.exe main.py build content\ornek.yaml
C:\WORKS\.venv\bin\python.exe main.py build content\ornek.yaml --upload
```

Çıktı: `output\<isim>\<isim>.mp4`

## Yapılandırma

- `config.yaml`: çözünürlük, altyazı stili, ses motoru, kanal varsayılanları (kategori, etiketler, gizlilik).
- `content\*.yaml`: her video için başlık, açıklama, etiketler ve sahneler (`text` + Pexels `query`, ya da yerel `clip`).
- `assets\music\`: buraya telifsiz mp3 koyarsan rastgele biri düşük sesle eklenir (ör. YouTube Ses Kitaplığı).

## Anahtarlar (git'e girmez)

| Ne | Nereden | Nereye |
|---|---|---|
| Pexels API anahtarı | https://www.pexels.com/api/ (ücretsiz) | `.env` → `PEXELS_API_KEY` |
| YouTube OAuth | Google Cloud Console → YouTube Data API v3'ü etkinleştir → OAuth consent screen (External, kendini test kullanıcısı ekle) → Credentials → OAuth client ID → **Desktop app** → JSON indir | `credentials\client_secret.json` |

İlk yüklemede tarayıcı açılır; izin verince `credentials\token.json` oluşur.
Not: Doğrulanmamış (test modundaki) Google projelerinden API ile yüklenen videolar YouTube tarafından private'a kilitlenir; zaten varsayılan private.

## Piper (Türkçe yerel ses)

`tools\piper\piper.exe` ve `tools\voices\tr_TR-dfki-medium.onnx` (+ `.onnx.json`) yoksa Windows SAPI sesi kullanılır (bu makinede yalnızca İngilizce ses var).

## Remotion (isteğe bağlı)

Daha süslü animasyonlu şablonlar istenirse ayrı bir Remotion (Node.js) projesi eklenebilir; ffmpeg hattı ondan bağımsız çalışır.

## Not: Python

`C:\WORKS\.venv` MSYS2 Python ile oluşturulmuş. Saf Python paketleri çalışıyor, ama derlenmiş paketler (cryptography, onnxruntime, numpy vb.) için tekerlek yok. Bu yüzden `google-auth<2.46` sabitlendi. İleride resmi CPython'a geçmek önerilir.
