# YouTube Shorts üretici

Senaryo (YAML) → seslendirme (Piper / Windows SAPI) → stok video (Pexels) → 9:16 video (ffmpeg, altyazılı) → YouTube'a **private** yükleme.
Tüm araçlar ücretsiz. Kanal konusundan bağımsızdır.

## Hızlı başlangıç

```powershell
cd C:\WORKS\PY\shorts
C:\WORKS\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env      # sonra anahtarları doldur
C:\WORKS\.venv\Scripts\python.exe main.py check
C:\WORKS\.venv\Scripts\python.exe main.py build content\facts\nature_facts_01.yaml
C:\WORKS\.venv\Scripts\python.exe main.py build content\facts\nature_facts_01.yaml --upload
```

Çıktı: `output\<isim>\<isim>.mp4`

## Kanal planı

Tek kanal (Calmtime Shorts), tamamen İngilizce, 3 konu:

| Konu | Klasör | Format |
|---|---|---|
| Rahatlatıcı | `content\relax\` | `mode: relax` |
| İlginç bilgiler | `content\facts\` | `mode: info` |
| Psikoloji | `content\psychology\` | `mode: info` (ölçülü dil, tıbbi tavsiye yok) |

Ses varsayılan olarak İngilizce (`config.yaml` → `tts.default_voice`). Bir senaryoda `voice: tr` yazarsan Türkçe okunur (örnek: `content\tr\`).

## İki format

| | Bilgi (`mode: info`) | Rahatlatıcı (`mode: relax`) |
|---|---|---|
| Ses | Türkçe seslendirme (Piper) | Konuşma yok, sadece müzik |
| Sahne süresi | Cümlenin uzunluğu belirler | `duration` (sn) ile sen belirlersin |
| Yazı | Her cümle altyazı olur | İsteğe bağlı kısa yazı (`text`), ortada |
| Müzik | İsteğe bağlı, kısık | **Zorunlu**, ana ses |
| Örnek | `content\facts\`, `content\psychology\` | `content\relax\` |

## Yapılandırma

- `config.yaml`: çözünürlük, altyazı stili, ses motoru, kanal varsayılanları (kategori, etiketler, gizlilik).
- `content\*.yaml`: her video için başlık, açıklama, etiketler ve sahneler (`text` + Pexels `query`, ya da yerel `clip`).
- `assets\music\`: buraya telifsiz mp3 koyarsan rastgele biri düşük sesle eklenir (ör. YouTube Ses Kitaplığı).

## Anahtarlar (git'e girmez)

Video kaynağı `config.yaml` → `stock.source` ile seçilir. `auto` hangi anahtar varsa onu kullanır; ikisi de varsa biri sonuç vermezse diğerini dener.

| Ne | Nereden | Nereye |
|---|---|---|
| Pixabay API anahtarı | https://pixabay.com/api/docs/ (ücretsiz, giriş yapınca sayfada görünür) | `.env` → `PIXABAY_API_KEY` |
| Pexels API anahtarı (isteğe bağlı) | https://www.pexels.com/api/ | `.env` → `PEXELS_API_KEY` |
| YouTube OAuth | Google Cloud Console → YouTube Data API v3'ü etkinleştir → OAuth consent screen (External, kendini test kullanıcısı ekle) → Credentials → OAuth client ID → **Desktop app** → JSON indir | `credentials\client_secret.json` |

İlk yüklemede tarayıcı açılır; izin verince `credentials\token.json` oluşur.
Not: Doğrulanmamış (test modundaki) Google projelerinden API ile yüklenen videolar YouTube tarafından private'a kilitlenir; zaten varsayılan private.

## Piper (Türkçe yerel ses)

Piper, `piper-tts` paketiyle çalışır. Ses modeli: `tools\voices\tr_TR-dfki-medium.onnx` (+ `.onnx.json`, huggingface.co/rhasspy/piper-voices). Başka bir ses için `config.yaml` → `piper_model` değiştir. Model yoksa Windows SAPI sesi kullanılır (bu makinede yalnızca İngilizce ses var).

## Remotion (isteğe bağlı)

Daha süslü animasyonlu şablonlar istenirse ayrı bir Remotion (Node.js) projesi eklenebilir; ffmpeg hattı ondan bağımsız çalışır.

## Python

`C:\WORKS\.venv` resmi Python 3.14 ile oluşturuldu (3.15'te Piper'ın ihtiyaç duyduğu onnxruntime henüz yok). Eski MSYS2 ortamı `C:\WORKS\.venv-msys2-yedek` olarak duruyor; sorun çıkmazsa silinebilir.

## Ses profilleri

`config.yaml` → `tts.profiles` içinde 8 hazır profil var (ses + hız + vurgu). Senaryoda `profile: <ad>` yazarak seçilir.

| Profil | Ses | Uygun konu |
|---|---|---|
| `hype_facts` | ABD erkek, hızlı | İlginç bilgiler |
| `documentary` | ABD erkek, derin, yavaş | Doğa, uzay, belgesel |
| `calm_therapist` | ABD kadın, sakin | Psikoloji, öz bakım |
| `bestie` | ABD kadın, samimi | Yaşam ipuçları |
| `british_storyteller` | İngiliz erkek | Tarih, hikâye |
| `british_elegant` | İngiliz kadın | Motivasyon, kültür |
| `casual_guy` | ABD erkek, gündelik | Listeler, "3 things..." |
| `mystery_night` | ABD erkek, alçak, yavaş | Gizemler, karanlık psikoloji |

Örnek sesleri üretmek için: `python main.py voices` → `output\ses_ornekleri\`. Kendi metninle denemek için: `python main.py voices --text "Your sentence here"`.

## Tam otomasyon

```powershell
python main.py queue                 # kuyrukta kaç senaryo var
python main.py auto                  # sıradaki 1 videoyu üret + private yükle
python main.py auto --count 3        # 3 video
python main.py auto --no-upload      # sadece üret
```

- Kuyruk: `content\queue\relax|facts|psychology\*.yaml`. Konular sırayla döner (`config.yaml` → `auto.rotation`).
- Yüklenen senaryo `content\done\<konu>\` klasörüne taşınır. Kayıt: `logs\auto_log.csv`.
- İzin dosyası yoksa video üretilir, yükleme izin dosyası gelince yapılır.
- `auto.publish_at: "18:00"` yazarsan videolar o saatte otomatik yayınlanır. Boş bırakırsan private kalır.
- Aynı stok görüntü ve müzik art arda kullanılmaz (`cache\clip_history.json`, `cache\music_history.json`).
- Zamanlayıcı `run_auto.bat` dosyasını çalıştırır. Çıktısı `logs\auto_run.log` dosyasına yazılır.
