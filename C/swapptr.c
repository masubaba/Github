#include <stdio.h>

void degistirici(int *ptr1 , int *ptr2);

int main()
{
int sayi1;
int sayi2;

printf("degistirmek istediginiz iki tane sayi1 ve sayi2 olmak üzere sayi degerleri giriniz:\n");
scanf("%d %d",&sayi1,&sayi2);
 

 degistirici( &sayi1 ,&sayi2);

printf("sayi1=%d\t sayi2=%d\n",sayi1,sayi2);

return 0;
}


void degistirici(int *ptr1 , int *ptr2) {

int temp;
temp=*ptr1;
*ptr1=*ptr2;
*ptr2=temp;

}



