// Portable layout shared by the SPI renderer and the native parser test.
#include "bench.h"
#include <string.h>

BenchScreen agv_lcd_pending;

static void label(unsigned row, unsigned at, const char *text) {
    while (*text && at < LCD_COLS) agv_lcd_pending[row][at++] = *text++;
}

static void hex_byte(unsigned row, unsigned at, uint8_t byte) {
    static const char hex[] = "0123456789ABCDEF";
    agv_lcd_pending[row][at] = hex[byte >> 4];
    agv_lcd_pending[row][at + 1] = hex[byte & 15];
}

// Six digits per counter. Keep the adjacent field intact even at UINT32_MAX.
static void count(unsigned row, unsigned end, uint32_t value) {
    if (value > 999999) {
        label(row, end - 6, "++++++");
        return;
    }
    do {
        agv_lcd_pending[row][--end] = '0' + value % 10;
        value /= 10;
    } while (value);
}

// Name only the six exact presets. Other payloads still show type and flags.
static const char *action(void) {
    const volatile uint8_t *p = agv_last_frame;
    if (!agv_last_status) return "STOP";
    if (agv_last_status != 3) return "BAD";
    if (p[4] == 4) return "ESTOP";
    if (p[12] != 6 || p[7] || p[8] || p[11]) return "OTHER";
    int16_t x = (int16_t)(p[5] | (p[6] << 8));
    int16_t z = (int16_t)(p[9] | (p[10] << 8));
    if (!z && x == 150) return "FWD";
    if (!z && x == -150) return "BACK";
    if (!x && z == 500) return "LEFT";
    if (!x && z == -500) return "RIGHT";
    return "OTHER";
}

uint16_t bench_layout(uint32_t now, uint32_t idr) {
    for (unsigned i = 0; i < LCD_ROWS; ++i) {
        memset(agv_lcd_pending[i], ' ', LCD_COLS);
        agv_lcd_pending[i][LCD_COLS] = 0;
    }
    uint64_t sum = (uint64_t)agv_rx_crc_err + agv_rx_format_err + agv_rx_overrun + agv_tx_timeout;
    uint32_t errors = sum > UINT32_MAX ? UINT32_MAX : (uint32_t)sum;
    uint16_t bg;
    label(0, 4, "AGV BENCH V4");
    // Only reply() publishes a complete, CRC-checked frame, in this same main loop.
    if (agv_last_frame[0] == 0xa5) {
        bg = agv_last_status ? 0xb120 : 0x034c;
        label(1, 0, agv_last_status ? "RX REJECT" : "RX OK");
        label(1, agv_last_status ? 10 : 6, action());
        label(1, agv_last_seq < 10 ? 18 : agv_last_seq < 100 ? 17 : 16, "S");
        count(1, 20, agv_last_seq);
        label(2, 1, "T00 F00 CRC OK 17B");
        hex_byte(2, 2, agv_last_frame[4]);
        hex_byte(2, 6, agv_last_frame[12]);
        for (unsigned i = 0; i < sizeof agv_last_frame; ++i)
            hex_byte(3 + i / 6, 1 + 3 * (i % 6), agv_last_frame[i]);
    } else {
        bg = errors ? 0xb120 : 0x32c4;
        label(1, 5, errors ? "LINK ERROR" : agv_rx_bytes ? "RX DATA" : "WAIT RX");
        label(2, 1, "USART10 115200 8N1");
        label(3, 0, "RX BYTES"); count(3, 20, agv_rx_bytes);
        label(4, 0, "CRC ERR"); count(4, 20, agv_rx_crc_err);
        label(5, 0, "PE3 F       R");
        count(5, 11, agv_pe3_falls); count(5, 19, agv_pe3_rises);
    }
    label(6, 0, "RX         ACK");
    count(6, 9, agv_rx_frames_valid); count(6, 20, agv_ack_tx);
    label(7, 0, "ACC        REJ");
    count(7, 9, agv_rx_accepted); count(7, 20, agv_rx_rejected);
    label(8, 0, "PE2 F       R");
    agv_lcd_pending[8][3] = (idr & 4) ? 'H' : 'L';
    count(8, 11, agv_pe2_falls); count(8, 19, agv_pe2_rises);
    label(9, 0, "ERR        UP      S");
    count(9, 9, errors); count(9, 19, now / 1000);
    return bg;
}
