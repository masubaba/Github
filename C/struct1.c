#include <stdio.h>

struct kitap
{
char ad[30];
int sayfa;
float fiyat;
};

int main()
{
struct kitap kitap1;

printf("kitap adi giriniz\n");
scanf("%s",kitap1.ad);

printf("sayfa sayisini giriniz\n");
scanf("%d",&kitap1.sayfa);

printf("fiyati giriniz\n");
scanf("%f",&kitap1.fiyat);


printf("-------------------\n");
printf("****kitap adi %s*****\n",kitap1.ad);
printf("***kitap adi %d***\n",kitap1.sayfa);
printf("**kitap adi %.2f**\n",kitap1.fiyat);

return 0;
}