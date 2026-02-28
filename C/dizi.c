#include <stdio.h>

int main() {

int i ;   
float toplam,ortalama ;
toplam=0;

float al[5];
printf("5 tane sayi giriniz\n");


for(i=0;i<5;i++){
scanf("%f",&al[i]);

toplam=toplam+al[i];

ortalama=toplam/5;
}
printf("ortalama %.2f dir\n",ortalama);
}