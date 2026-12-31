// Host-only stand-ins for the ISR counters and the physical ACK transmitter.
#include "bench.h"
#include <stdio.h>
#include <string.h>
#include <assert.h>

volatile uint32_t agv_rx_bytes, agv_rx_overrun, agv_tx_timeout;
volatile uint32_t agv_pe2_falls, agv_pe3_falls, agv_pe2_rises, agv_pe3_rises;

int bench_send(const uint8_t *ack) {
    return 1;
}

static void show(uint32_t ms) {
    bench_layout(ms, 12);
    for (unsigned i = 0; i < LCD_ROWS; ++i) {
        assert(agv_lcd_pending[i][LCD_COLS] == 0);
        assert(strlen(agv_lcd_pending[i]) == LCD_COLS);
        puts(agv_lcd_pending[i]);
    }
}

int main(void) {
    unsigned b;
    show(0);
    while (scanf("%x", &b) == 1) {
        ++agv_rx_bytes;
        bench_byte(b, agv_rx_bytes);
        if (agv_rx_bytes % 17 == 0) show(agv_rx_bytes);
    }
    agv_rx_frames_valid = agv_pe2_falls = 999999;
    agv_ack_tx = agv_pe2_rises = 1000000;
    agv_rx_accepted = agv_rx_rejected = agv_rx_overrun = UINT32_MAX;
    show(UINT32_MAX);
    return 0;
}
