// siktiğimin hayatı bana bu kodu yazdırdı 

#include <stdio.h> 

int main() {

float gelir,harcama,durum;
int sayi,i ;

float toplamharcama=0 ;

do{
   printf("kac tane sey alman gerekiyor\n");
   scanf("%d",&sayi);
   if(sayi<=0)
   printf("\nduzgun sayi gir aq****\n");
}while(sayi<=0);

do{
   printf("parani gir \n");
   scanf("%f",&gelir);
   if(gelir<=0)
   printf("\nduzgun sayi gir aq****\n");
}while(gelir<=0);



for(i=1;i<=sayi;i++){

printf("%d. aldigin seyin parasini gir\n",i);
scanf("%f",&harcama);

toplamharcama+=harcama;
}

durum=gelir-toplamharcama;

printf("--------------------------\n");
printf("su an durum bu %.2f\n",durum);

return 0 ;
}