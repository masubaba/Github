#include <stdio.h> 

int main() {
	
int ogrencisayisi,i ;
float vizenotu,finalnotu,yilsonunotu ;

int gecensayisi=0 ;
int kalansayisi=0 ;
float sinifgeneltoplam=0 ;

do{
	printf("ogrenci sayisini giriniz(1-50)\n");
	scanf("%d" , &ogrencisayisi ) ;
	if (ogrencisayisi<=0 || ogrencisayisi>50)
	printf("yanlıs degerler girdiniz tekrar deneyin\n");  
	}while(ogrencisayisi<=0 || ogrencisayisi>50); 
	
	for(i=1;i<=ogrencisayisi;i++) {
		do{
			printf("%d. ogrencinin vize notunu giriniz\n",i);
			scanf("%f",&vizenotu);
			if(vizenotu<0 || vizenotu>100) 
			printf("degerleri yanlıs girdiniz tekrar deneyin\n");
			}while (vizenotu<0 || vizenotu>100); 
		
		do{
			printf("%d. ogrencinin final notunu giriniz\n",i);
			scanf("%f",&finalnotu);
			if(finalnotu<0 || finalnotu>100) 
			printf("degerleri yanlıs girdiniz tekrar deneyin\n");
			}while (finalnotu<0 || finalnotu>100); 
		
		
	yilsonunotu=(vizenotu*0.4)+(finalnotu*0.6) ;
    sinifgeneltoplam+=yilsonunotu ;
	
	if(yilsonunotu>=60) {
		 
	
printf("%d. ogrenci gectı notu %2f\n",i,yilsonunotu);
gecensayisi++ ;
}
else {
printf("%d. ogrenci kaldi notu %2f\n",i,yilsonunotu);
kalansayisi++ ; }

}

	 if(ogrencisayisi>0){
		printf("sinif genel ortalamasi %2f\n",sinifgeneltoplam/ogrencisayisi); 
		printf("gecen sayisi %d\n",gecensayisi) ;
		printf("kalan sayisi %d\n",kalansayisi) ; 
		printf("sinava giren sayisi %d\n",ogrencisayisi) ; }
	
		 return 0 ;
		 
	}
	
	