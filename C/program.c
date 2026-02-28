#include <stdio.h>
#include <stdlib.h>

// TURAN ARDA BOSTANOĞLU - HARDCORE FINAL KAMPI
// Hedef: Yüksek Başarı, Fizik Öncelikli, Sınırları Zorlayan Program

void html_header(FILE *f) {
    fprintf(f, "<!DOCTYPE html>\n<html>\n<head>\n");
    fprintf(f, "<meta charset='UTF-8'>\n");
    fprintf(f, "<title>HARDCORE FINAL KAMPI</title>\n");
    fprintf(f, "<style>\n");
    fprintf(f, "body { font-family: 'Arial Black', Gadget, sans-serif; background: #1a1a1a; color: #ddd; padding: 20px; }\n");
    fprintf(f, ".container { background: #2c2c2c; width: 95%%; margin: 0 auto; padding: 15px; border: 2px solid #c0392b; box-shadow: 0 0 20px rgba(192, 57, 43, 0.5); }\n");
    fprintf(f, "h1 { color: #e74c3c; text-align: center; text-transform: uppercase; letter-spacing: 2px; border-bottom: 2px solid #e74c3c; }\n");
    fprintf(f, "table { width: 100%%; border-collapse: collapse; margin-top: 10px; font-size: 11px; }\n"); // Fontu küçülttük ki detay sığsın
    fprintf(f, "th { background-color: #c0392b; color: white; padding: 8px; border: 1px solid #444; font-size: 13px; }\n");
    fprintf(f, "td { border: 1px solid #555; padding: 6px; text-align: center; color: #eee; vertical-align: top; }\n");
    
    // RENK KODLARI (Psikolojik Baskı İçin)
    fprintf(f, ".saat { background: #333; font-weight: bold; color: #e74c3c; width: 70px; }\n");
    fprintf(f, ".fizik { background: #5a2a2a; border-left: 4px solid #e74c3c; font-weight: bold; } /* FİZİK (Kırmızı) */\n");
    fprintf(f, ".mat { background: #2a3b5a; border-left: 4px solid #3498db; } /* MATEMATİK (Mavi) */\n");
    fprintf(f, ".yazilim { background: #274e13; border-left: 4px solid #2ecc71; } /* YAZILIM (Yeşil) */\n");
    fprintf(f, ".okul { background: #444; color: #aaa; font-style: italic; } /* OKUL */\n");
    fprintf(f, ".spor { background: #d35400; color: white; font-weight: bold; } /* SPOR */\n");
    fprintf(f, ".yemek { background: #000; color: #888; font-size: 10px; } /* YEMEK */\n");
    
    fprintf(f, "</style>\n</head>\n<body>\n");
    fprintf(f, "<div class='container'>\n");
}

void tablo_icerik(FILE *f) {
    fprintf(f, "<h1>TURAN ARDA - NO PAIN NO GAIN FINAL KAMPI</h1>\n");
    fprintf(f, "<p style='text-align:center; color:#fff;'>\"Kütüphane kapanana kadar değil, iş bitene kadar!\" - Fizik Öncelikli Program</p>\n");

    fprintf(f, "<table>\n");
    fprintf(f, "<thead><tr><th>SAAT</th> <th>PAZARTESİ</th> <th>SALI</th> <th>ÇARŞAMBA</th> <th>PERŞEMBE</th> <th>CUMA (FULL KAMP)</th> <th>CUMARTESİ</th> <th>PAZAR</th></tr></thead>\n<tbody>\n");

    // 09:00 - 10:00 KAHVALTI
    fprintf(f, "<tr><td class='saat'>09:00</td> <td class='fizik'>Uyanış & FİZİK FORMÜL EZBERİ</td> <td class='okul'>DERS: FİZ101<br>(Okuldasın)</td> <td class='mat'>Uyanış & TÜREV FORMÜLLERİ</td> <td class='okul'>DERS: YZM105<br>(Okuldasın)</td> <td class='fizik'>Uyanış & VEKTÖRLER TEKRAR</td> <td class='fizik'>Uyanış & HIZLI TEKRAR</td> <td class='fizik'>Uyanış & SINAV MODU</td></tr>\n");

    // 10:30 - 12:30 BLOK 1
    fprintf(f, "<tr><td class='saat'>10:30<br>12:30</td> \
    <td class='fizik'><strong>ODAK: FİZİK 1</strong><br>Kinematik & Vektörler<br>(Ev/Kütüphane)</td> \
    <td class='okul'>DERS: FİZ101<br>Derste Not Tut!</td> \
    <td class='okul'>DERS: MAT101<br>Türev/Limit</td> \
    <td class='fizik'><strong>KÜTÜPHANE</strong><br>Newton Yasaları<br>Zor Sorular</td> \
    <td class='fizik'><strong>KÜTÜPHANE</strong><br>İş, Güç, Enerji<br>(Konu + Soru)</td> \
    <td class='mat'><strong>KÜTÜPHANE</strong><br>MAT101: Limit/Süreklilik<br>Çıkmış Sorular</td> \
    <td class='fizik'><strong>KÜTÜPHANE</strong><br>Tüm FİZİK Konuları<br>Genel Deneme</td></tr>\n");

    // 13:30 - 15:30 BLOK 2
    fprintf(f, "<tr><td class='saat'>13:30<br>15:30</td> \
    <td class='okul'>DERS: YZM101<br>(Algoritma)</td> \
    <td class='okul'>DERS: YZM103<br>(Programlama)</td> \
    <td class='okul'>LABORATUVARLAR<br>Kodları dene!</td> \
    <td class='mat'><strong>KÜTÜPHANE</strong><br>MAT101: Türev Alma<br>Kurallarını Yut</td> \
    <td class='yazilim'><strong>KÜTÜPHANE</strong><br>YZM: Pointer/Array<br>Kod Yaz (Kağıda)</td> \
    <td class='fizik'><strong>KÜTÜPHANE</strong><br>FİZİK: Atışlar<br>Momentum</td> \
    <td class='mat'><strong>KÜTÜPHANE</strong><br>MAT101 & YZM<br>Eksik Kapatma</td></tr>\n");

    // 16:00 - 19:00 SPOR / ETÜT
    fprintf(f, "<tr><td class='saat'>16:00<br>19:00</td> \
    <td class='kutuphane'><strong>KÜTÜPHANE</strong><br>MAT101 Soru Çözümü<br>(Limitsiz)</td> \
    <td class='spor'>SPOR ANTRENMANI<br>(16:00-19:00)<br>Deşarj Ol</td> \
    <td class='yazilim'><strong>KÜTÜPHANE</strong><br>C Dili: Döngüler<br>Bol Örnek Çöz</td> \
    <td class='spor'>SPOR ANTRENMANI<br>(16:00-19:00)<br>Disiplin</td> \
    <td class='fizik'><strong>KÜTÜPHANE</strong><br>FİZİK: Rotasyon<br>Tork/Denge</td> \
    <td class='spor'>SPOR ANTRENMANI<br>(16:00-19:00)</td> \
    <td class='okul'>DİNLENME & YÜRÜYÜŞ<br>Zihni Boşalt</td></tr>\n");

    // 19:00 YEMEK
    fprintf(f, "<tr><td class='saat'>19:00</td> <td colspan='7' class='yemek'>HIZLI AKŞAM YEMEĞİ - 45 DAKİKA MAKSİMUM</td></tr>\n");

    // 20:00 - 22:00 KÜTÜPHANE FİNALİ
    fprintf(f, "<tr><td class='saat'>20:00<br>22:00</td> \
    <td class='fizik'><strong>KÜTÜPHANE (Kapanış)</strong><br>Fizik: Çıkmış Vize<br>Sorularını Çöz</td> \
    <td class='yazilim'><strong>EVDE ÇALIŞMA</strong><br>YZM103: Algoritma<br>Mantığı (Spor Sonrası)</td> \
    <td class='fizik'><strong>KÜTÜPHANE (Kapanış)</strong><br>Fizik: En Zorlandığın<br>Konuya Aban</td> \
    <td class='mat'><strong>EVDE ÇALIŞMA</strong><br>MAT101: Formül Tekrarı<br>(Spor Sonrası)</td> \
    <td class='fizik'><strong>KÜTÜPHANE (Kapanış)</strong><br>Fizik Deneme Sınavı 1<br>Süre Tutarak</td> \
    <td class='yazilim'><strong>EVDE ÇALIŞMA</strong><br>YZM Proje/Ödev<br>Kontrolü</td> \
    <td class='fizik'><strong>SON HAZIRLIK</strong><br>Sınav Stratejisi<br>Çanta Hazırlığı</td></tr>\n");

    // 22:30 - 23:30 EKSTRA MESAİ (HOME)
    fprintf(f, "<tr><td class='saat'>22:30<br>23:30</td> \
    <td class='mat'><strong>EVDE MESAİ</strong><br>MAT101: 20 Soru Çöz<br>Yatmadan Önce</td> \
    <td class='okul'>Serbest Okuma / Uyku<br>(Vücut Dinlensin)</td> \
    <td class='mat'><strong>EVDE MESAİ</strong><br>MAT101: Türev Sorusu<br>Çözmeden Uyuma</td> \
    <td class='okul'>Serbest Okuma / Uyku<br>(Kas Gelişimi)</td> \
    <td class='yazilim'><strong>EVDE MESAİ</strong><br>C Kodlarını İncele<br>Hata Bulma Çalış</td> \
    <td class='okul'>Erken Uyku<br>Pazar Dinç Kalk</td> \
    <td class='okul'>ERKEN UYKU<br>Sınav Sabahı İçin</td></tr>\n");

    fprintf(f, "</tbody></table>\n");
    fprintf(f, "<div style='margin-top:15px; color:#aaa; font-size:12px;'>* Hafta Sonu Kütüphane 17:00'de kapanır, program ev çalışması ile devam eder.<br>* Salı-Perş-Cmt Spor günleri olduğu için akşamlar daha hafif tutulmuştur, uykunu almalısın.</div>");
    fprintf(f, "</div></body></html>");
}

int main() {
    FILE *f = fopen("Turan_Arda_Hardcore_Plan.html", "w");
    if (f == NULL) return 1;
    html_header(f);
    tablo_icerik(f);
    fclose(f);
    printf("HARDCORE Program Hazir: Turan_Arda_Hardcore_Plan.html dosyasini ac!\n");
    return 0;
}