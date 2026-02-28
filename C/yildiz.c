#include <stdio.h>





int main()
{
int sifre;
int x ;
float bakiye=0;
float yatirma;
float cek;
int i;


//sifre 1903//    
for(i=1;i<=3;i++){
printf("sifrenizi giriniz\n");
scanf("%d",&sifre);

if(sifre==1903)
printf("giris basarili\n");
else 
printf("%d hakkiniz kaldi\n",3-i);
}while(sifre==1903);


printf("---------------------\n");
printf("-1- bakiyeyi gor\n");
printf("---------------------\n");
printf("-2- para yatir\n");
printf("---------------------\n");
printf("-3- para cek\n");
printf("---------------------\n");
printf("-4- cikis\n");
printf("---------------------\n");
scanf("%d",&x);

switch(x)
{
case 1: 
printf("bakiyeniz %.2f\n",bakiye);
break;

case 2:
printf("yatiracaginiz miktari girin\n");
scanf("%f",&yatirma);

printf("%f",bakiye);
}
return 0;
}