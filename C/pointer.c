#include <stdio.h> 

int main()
{

int x=10 ;

int *xptr=&x ;
*xptr=20;

printf("x in adresi %p",xptr);// &x ile de adres alınıyor
printf("x in degeri %d",*xptr);

 ;



return 0;
}
