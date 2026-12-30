// DM MC02 LCD: SPI1 TX only, 280 x 240, RGB565. No framebuffer or DMA.
#include "stm32h723xx.h"
#include "bench.h"
#include <string.h>

enum { WIDTH = 280, ROWS = 10, COLS = 20, GLYPH_W = 12, GLYPH_H = 24 };
volatile uint32_t agv_lcd_ready, agv_lcd_fault, agv_lcd_updates, agv_lcd_bytes;
volatile uint32_t agv_lcd_ms, agv_lcd_max_line_ms;
volatile char agv_lcd_text[ROWS][COLS+1]; // Last completed lines, not panel readback.

#define LCD_RES_Clr() (GPIOB->BSRR = GPIO_BSRR_BR11)
#define LCD_RES_Set() (GPIOB->BSRR = GPIO_BSRR_BS11)
#define LCD_BLK_Set() (GPIOB->BSRR = GPIO_BSRR_BS10)

static void HAL_Delay(uint32_t ms) {
    uint32_t start = bench_ms();
    while (bench_ms() - start <= ms) bench_drain();
}

static int spi_wait(uint32_t mask, uint32_t start) {
    while (!(SPI1->SR & mask)) {
        if (bench_ms() - start >= 5) return 0;
    }
    return 1;
}

static void spi_write(const uint8_t *buf, unsigned size) {
    if (agv_lcd_fault) return;
    uint32_t start = bench_ms();
    GPIOE->BSRR = GPIO_BSRR_BR15;
    SPI1->CR2 = size;
    SPI1->CR1 |= SPI_CR1_SPE;
    SPI1->CR1 |= SPI_CR1_CSTART;
    for (unsigned i=0; i<size; ++i) {
        if (!spi_wait(SPI_SR_TXP, start)) goto fault;
        *(volatile uint8_t *)&SPI1->TXDR = buf[i];
    }
    if (!spi_wait(SPI_SR_EOT, start)) goto fault;
    if (SPI1->SR & (SPI_SR_MODF | SPI_SR_TIFRE | SPI_SR_UDR | SPI_SR_OVR)) goto fault;
    SPI1->IFCR = SPI_IFCR_EOTC | SPI_IFCR_TXTFC;
    // Leave CS low until the last clock edge has cleared the pad.
    __DSB();
    GPIOE->BSRR = GPIO_BSRR_BS15;
    SPI1->CR1 &= ~SPI_CR1_SPE;
    agv_lcd_bytes += size;
    return;
fault:
    agv_lcd_fault = 0x80000000u | SPI1->SR;
    agv_lcd_ready = 0;
    GPIOE->BSRR = GPIO_BSRR_BS15;
    SPI1->CR1 &= ~SPI_CR1_SPE;
}

static void LCD_WR_REG(uint8_t cmd) {
    GPIOD->BSRR = GPIO_BSRR_BR10;
    spi_write(&cmd, 1);
    GPIOD->BSRR = GPIO_BSRR_BS10;
}

static void LCD_WR_DATA8(uint8_t data) { spi_write(&data, 1); }
static void LCD_WR_DATA(uint16_t data) {
    uint8_t bytes[] = {data >> 8, data & 255};
    spi_write(bytes, 2);
}

// Exact LCD_Init, LCD_Address_Set and ASCII subset from CtrBoard-H7_LCD.
#include "dm_lcd.inc"

static void pin(GPIO_TypeDef *port, unsigned n, unsigned mode) {
    unsigned shift = 2*n;
    port->OTYPER &= ~(1u << n);
    port->PUPDR &= ~(3u << shift);
    port->OSPEEDR = (port->OSPEEDR & ~(3u << shift)) | (1u << shift);
    if (mode == 2) { // Both SPI pins are AF5 and in AFRL.
        port->AFR[0] = (port->AFR[0] & ~(15u << (4*n))) | (5u << (4*n));
    }
    port->MODER = (port->MODER & ~(3u << shift)) | (mode << shift);
}

void display_init(void) {
    RCC->AHB4ENR |= RCC_AHB4ENR_GPIOBEN | RCC_AHB4ENR_GPIODEN | RCC_AHB4ENR_GPIOEEN;
    RCC->D1CCIPR &= ~RCC_D1CCIPR_CKPERSEL; // HSI -> per_ck -> SPI123
    RCC->D2CCIP1R = (RCC->D2CCIP1R & ~RCC_D2CCIP1R_SPI123SEL) | RCC_D2CCIP1R_SPI123SEL_2;
    RCC->APB2ENR |= RCC_APB2ENR_SPI1EN;
    (void)RCC->APB2ENR;
    GPIOE->BSRR = GPIO_BSRR_BS15;
    GPIOB->BSRR = GPIO_BSRR_BR10 | GPIO_BSRR_BR11;
    GPIOD->BSRR = GPIO_BSRR_BS10;
    pin(GPIOE, 15, 1); // CS
    pin(GPIOB, 10, 1); // BLK
    pin(GPIOB, 11, 1); // RES
    pin(GPIOD, 10, 1); // DC
    SPI1->CR1 = SPI_CR1_SSI;
    SPI1->CFG1 = SPI_CFG1_MBR_1 | 7u; // 64 MHz / 8, 8 bits, FIFO threshold 1
    SPI1->CFG2 = SPI_CFG2_MASTER | SPI_CFG2_SSM | SPI_CFG2_COMM_0 |
                 SPI_CFG2_CPOL | SPI_CFG2_AFCNTR; // First edge, idle high, MSB first
    pin(GPIOB, 3, 2);  // SCK, no SWO
    pin(GPIOD, 7, 2);  // MOSI
    LCD_Init();
    if (!agv_lcd_fault) agv_lcd_ready = 1;
}

// Twenty cells leave 20 pixels at each edge. Each row has a trailing NUL for SWD.
static char lines[ROWS][COLS+1];
static uint16_t status_bg;
static void number(unsigned row, unsigned end, uint32_t value) {
    do {
        lines[row][--end] = '0' + value % 10;
        value /= 10;
    } while (value && end);
}

static void label(unsigned row, unsigned at, const char *text) {
    while (*text && at < COLS) lines[row][at++] = *text++;
}

// Never let a large edge count overwrite a label or the other field.
static void compact(unsigned row, unsigned end, uint32_t value) {
    if (value > 999999) label(row, end-6, "++++++");
    else number(row, end, value);
}

static void pad_row(unsigned row, unsigned pin, uint32_t idr, uint32_t falls, uint32_t rises) {
    label(row, 0, "PE  : F      R");
    lines[row][2] = '0' + pin;
    lines[row][3] = (idr & (1u << pin)) ? 'H' : 'L';
    compact(row, 13, falls);
    compact(row, 20, rises);
}

static void snapshot(uint32_t now) {
    for (unsigned i=0; i<ROWS; ++i) memset(lines[i], ' ', COLS);
    uint32_t errors = agv_rx_crc_err + agv_rx_format_err + agv_rx_overrun + agv_tx_timeout;
    unsigned classified = agv_rx_accepted || agv_rx_rejected;
    const char *state;
    if (classified) {
        state = agv_last_status ? "RX REJECT" : "RX OK STOP";
        status_bg = agv_last_status ? 0xb120 : 0x034c;
        label(8, 0, "SEQ     STATUS");
        number(8, 7, agv_last_seq);
        number(8, 18, agv_last_status);
    } else {
        state = errors ? "LINK ERROR" : agv_rx_bytes ? "RX DATA" : "WAIT RX";
        status_bg = errors ? 0xb120 : 0x32c4;
        label(8, 0, "SEQ --- STATUS  --");
    }
    label(0, 4, "AGV BENCH V3");
    label(1, (COLS - strlen(state))/2, state);
    label(2, 0, "RX BYTES"); number(2, COLS, agv_rx_bytes);
    label(3, 0, "ACK TX"); number(3, COLS, agv_ack_tx);
    label(4, 0, "OK        ACC");
    compact(4, 9, agv_rx_frames_valid); compact(4, COLS, agv_rx_accepted);
    label(5, 0, "RJ        ERR");
    compact(5, 9, agv_rx_rejected); compact(5, COLS, errors);
    uint32_t idr = GPIOE->IDR;
    pad_row(6, 2, idr, agv_pe2_falls, agv_pe2_rises);
    pad_row(7, 3, idr, agv_pe3_falls, agv_pe3_rises);
    label(9, 1, "UART10  UP       S"); number(9, 18, now/1000);
}

static void scanline(unsigned row, unsigned y) {
    static uint8_t buf[2*WIDTH];
    uint16_t bg = row == 0 ? 0x118a : row == 1 ? status_bg : row%2 ? 0x0863 : 0x10c5;
    unsigned left = (WIDTH - COLS * GLYPH_W)/2;
    for (unsigned x=0; x<WIDTH; ++x) {
        uint16_t pixel = bg;
        if (x >= left && x < WIDTH-left) {
            unsigned col = (x-left)/GLYPH_W, bit = (x-left)%GLYPH_W;
            const uint8_t *glyph = ascii_2412[lines[row][col]-' '];
            if (glyph[2*y + bit/8] & (1u << (bit%8)))
                pixel = (row >= 2 && col >= 10 && row < 8) ? 0x57ff : 0xffff;
        }
        buf[2*x] = pixel >> 8;
        buf[2*x+1] = pixel & 255;
    }
    unsigned py = row*GLYPH_H + y;
    LCD_Address_Set(0, py, WIDTH-1, py);
    spi_write(buf, sizeof buf);
}

void display_step(void) {
    static unsigned row = ROWS, y, changed;
    static uint32_t last;
    if (!agv_lcd_ready) return;
    uint32_t start = bench_ms();
    if (row == ROWS) {
        if (start - last < 200) return;
        last = start;
        snapshot(start);
        row = changed = 0;
    }
    if (y == 0) {
        unsigned i = 0;
        while (i < COLS && agv_lcd_text[row][i] == lines[row][i]) ++i;
        if (i == COLS) {
            ++row;
            goto finish;
        }
    }
    scanline(row, y);
    if (agv_lcd_fault) return;
    uint32_t elapsed = bench_ms() - start;
    if (elapsed > agv_lcd_max_line_ms) agv_lcd_max_line_ms = elapsed;
    if (++y == GLYPH_H) {
        for (unsigned i=0; i<COLS; ++i) agv_lcd_text[row][i] = lines[row][i];
        ++row;
        y = 0;
        changed = 1;
    }
finish:
    if (row == ROWS && changed) {
        agv_lcd_ms = bench_ms();
        ++agv_lcd_updates;
    }
}
