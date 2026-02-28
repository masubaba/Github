#include <stdio.h>

int main() {
    int aracSayisi, i;
    int aracturu, aracsaati;
    float oAnkiUcret, gunSonuCiro = 0; // Toplam geliri burada biriktireceğiz.

    // 1. ADIM: Araç sayısını (N) al ve kontrol et [cite: 189, 190]
    do {
        printf("Gunluk toplam arac sayisini (N) giriniz: ");
        scanf("%d", &aracSayisi);
        if (aracSayisi <= 0)
            printf("Arac sayisi pozitif olmalidir! Tekrar deneyin.\n");
    } while (aracSayisi <= 0);

    // 2. ADIM: Araç sayısı kadar döngü kur (Her araç için sırayla işlem) [cite: 191]
    for (i = 1; i <= aracSayisi; i++) {
        
        printf("\n--- %d. Arac Bilgileri ---\n", i);
        printf("1-Otomobil (20 TL)\n2-Kamyonet (30 TL)\n3-Motorsiklet (10 TL)\n");
        
        // Araç türü kontrolü (1, 2 veya 3 girilmeli) [cite: 187]
        do {
            printf("Arac turunu seciniz (1-3): ");
            scanf("%d", &aracturu);
            if (aracturu < 1 || aracturu > 3)
                printf("Hatali tur! Lutfen 1, 2 veya 3 giriniz.\n");
        } while (aracturu < 1 || aracturu > 3);

        // Park süresi kontrolü (Pozitif olmalı) [cite: 185]
        do {
            printf("Park suresini (saat) giriniz: ");
            scanf("%d", &aracsaati);
            if (aracsaati <= 0)
                printf("Park suresi pozitif olmalidir!\n");
        } while (aracsaati <= 0);

        // 3. ADIM: Ücret Hesaplama [cite: 195]
        switch (aracturu) {
            case 1: oAnkiUcret = aracsaati * 20; break;
            case 2: oAnkiUcret = aracsaati * 30; break;
            case 3: oAnkiUcret = aracsaati * 10; break;
        }

        // 200 TL Üst Sınır Kuralı [cite: 186]
        if (oAnkiUcret > 200) {
            oAnkiUcret = 200;
        }

        // Günlük toplam gelire ekle [cite: 196]
        gunSonuCiro += oAnkiUcret;
        
        // Bilgi amaçlı ekrana yazalım (Ödev zorunlu tutmamış ama görmek iyidir)
        printf("Bu aractan alinan ucret: %.2f TL\n", oAnkiUcret);
    }

    // 4. ADIM: Gün Sonu Raporu [cite: 197]
    printf("\n==================================\n");
    printf("Gun sonu toplam geliri: %.2f TL\n", gunSonuCiro);

    // Gelir Sınıflandırması [cite: 199, 200, 201, 202]
    if (gunSonuCiro > 2000) {
        printf("Gelir duzeyi: yuksek\n");
    } else if (gunSonuCiro >= 1000) {
        printf("Gelir duzeyi: orta\n");
    } else {
        printf("Gelir duzeyi: dusuk\n");
    }

    return 0;
}