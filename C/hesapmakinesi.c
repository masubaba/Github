#include <stdio.h>

int main() {

float number1 , number2 , result ;

int calculator ;

    printf("chosee your calculator\n 1=+ , 2=- , 3=* , 4=/ \n") ;
      scanf("%d", &calculator) ;

      printf("select number1 and number2\n") ;
       scanf("%f %f", &number1 , &number2) ;

                         switch(calculator) {

                 case 1: 
        result=number1+number2 ;
        printf("result is %f\n" ,result) ;
        break;

                 case 2: 
        result=number1-number2 ;
        printf("result is %f\n" ,result) ;
        break;         
                 
                 case 3: 
        result=number1*number2 ;
        printf("result is %f\n", result) ;
        break;         

         
                 case 4:
        result=number1/number2 ;
        printf("result is %f\n", result) ;
        break;         

             }
               
return 0 ;
}