#ifndef MC02_BENCH_H
#define MC02_BENCH_H

#include <stdint.h>

extern volatile uint32_t agv_rx_bytes, agv_rx_overrun, agv_tx_timeout;
extern volatile uint32_t agv_rx_frames_valid, agv_rx_crc_err, agv_rx_format_err;
extern volatile uint32_t agv_rx_accepted, agv_rx_rejected, agv_ack_tx;
extern volatile uint32_t agv_pe2_falls, agv_pe3_falls, agv_pe2_rises, agv_pe3_rises;
extern volatile uint8_t agv_last_seq, agv_last_status, agv_last_frame[17];

uint32_t bench_ms(void);
void bench_drain(void);
void bench_gap(void);
void bench_byte(uint8_t b, uint32_t ms);
int bench_send(const uint8_t *ack);
enum { LCD_ROWS = 10, LCD_COLS = 20 };
typedef char BenchScreen[LCD_ROWS][LCD_COLS + 1];
extern BenchScreen agv_lcd_pending;
extern volatile BenchScreen agv_lcd_text;
uint16_t bench_layout(uint32_t now, uint32_t idr);
void display_init(void);
void display_step(void);

#endif
