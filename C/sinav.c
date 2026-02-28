#include <stdio.h>

int main() {
    int ogrenciSayisi, i;
    float vizeNotu, finalNotu, yilsonuNotu;
    
    int gecenSayisi = 0;
    int kalanSayisi = 0;
    float sinifGenelToplami = 0;
    do {
        printf("Ogrenci sayisini giriniz (1-50): ");
        scanf("%d", &ogrenciSayisi);
        
        if (ogrenciSayisi < 1 || ogrenciSayisi > 50) {
            printf("Hatali giris! Ogrenci sayisi 1 ile 50 arasinda olmalidir.\n");
        }
    } while (ogrenciSayisi < 1 || ogrenciSayisi > 50);

    for (i = 1; i <= ogrenciSayisi; i++) {
        
        printf("\n--- %d. Ogrenci Bilgileri ---\n", i);

        do {
            printf("%d. ogrencinin Vize notu: ", i);
            scanf("%f", &vizeNotu);
            if (vizeNotu < 0 || vizeNotu > 100)
                printf("Hatali not! 0 ile 100 arasinda giriniz.\n");
        } while (vizeNotu < 0 || vizeNotu > 100);

        do {
            printf("%d. ogrencinin Final notu: ", i);
            scanf("%f", &finalNotu);
            if (finalNotu < 0 || finalNotu > 100)
                printf("Hatali not! 0 ile 100 arasinda giriniz.\n");
        } while (finalNotu < 0 || finalNotu > 100);

        yilsonuNotu = (vizeNotu * 0.4) + (finalNotu * 0.6);
        
        sinifGenelToplami += yilsonuNotu;

        if (yilsonuNotu >= 60) {
            printf("%d. ogrenci: Gecti (Not: %.2f)\n", i, yilsonuNotu);
            gecenSayisi++;
        } else {
            printf("%d. ogrenci: Kaldi (Not: %.2f)\n", i, yilsonuNotu);
            kalanSayisi++;
        }
    }

    printf("Gecen ogrenci sayisi: %d\n", gecenSayisi);
    printf("Kalan ogrenci sayisi: %d\n", kalanSayisi);
    
    if (ogrenciSayisi > 0) {
        printf("Sinif ortalamasi: %.2f\n", sinifGenelToplami / ogrenciSayisi);
    }

    return 0;
}