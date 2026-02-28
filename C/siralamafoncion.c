#include <stdio.h>

// Fonksiyon bildirimi (prototype)
int max3(int a, int b, int c);

int main() {
    int x, y, z;

    printf("3 sayi gir: ");
    scanf("%d %d %d", &x, &y, &z);

    int sonuc = max3(x, y, z);

    printf("En buyuk sayi: %d\n", sonuc);

    return 0;
}

// Fonksiyonun tanimi (asıl kod burada)
int max3(int a, int b, int c) {
    int max = a;

    if (b > max)
        max = b;
    if (c > max)
        max = c;

    return max;
}
