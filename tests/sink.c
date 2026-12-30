#include <stdio.h>
#include <stdint.h>
extern void bench_byte(uint8_t,uint32_t);
extern volatile uint32_t agv_rx_accepted,agv_rx_rejected,agv_rx_frames_valid,agv_rx_crc_err;
int bench_send(const unsigned char *a){
    for(int i=0;i<12;i++) printf("%02X",a[i]);
    puts(""); return 1;
}
int main(void){
    unsigned b,ms=0;
    while(scanf("%x",&b)==1){
        if(b==256) ms+=20;
        else bench_byte(b,ms);
    }
    return !(agv_rx_accepted==3 && agv_rx_rejected==14 && agv_rx_frames_valid==8 && agv_rx_crc_err==1);
}
