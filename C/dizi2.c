#include <stdio.h>

int main() {
    int i; 
    float enbuyuk;   
    float al[5];

    printf("5 tane sayi giriniz\n");

    for(i = 0; i < 5; i++) {
        scanf("%f", &al[i]); // Sayıyı al (Örn: 90)

        // --- DÜZELTME BURADA ---
        
        // Eğer bu ilk tur ise (i==0), mecburen en büyük budur.
        if (i == 0) {
            enbuyuk = al[i]; 
        }
        // Eğer ilk tur değilse, kıyaslama yap
        else {
            if (al[i] > enbuyuk) {
                enbuyuk = al[i];
            }
        }
    }

    printf("En buyuk sayi %.2f dir\n", enbuyuk);
    return 0;
}