#include <stdio.h>
#include <string.h>

int main()
{
int i=0;

char metin[1000];
puts("metin girin");
fgets(metin,1000,stdin);

   while(metin[i]!='\0'){
i++;
}
printf("\n %d tane karakter var",i);
return 0;
}