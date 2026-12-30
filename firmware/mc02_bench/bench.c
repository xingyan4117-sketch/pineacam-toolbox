#include "stm32h723xx.h"
#include "bench.h"

volatile uint32_t agv_pe2_falls, agv_pe3_falls, agv_heartbeat_tx;
volatile uint32_t agv_pe2_rises, agv_pe3_rises;
volatile uint32_t agv_pe2_edge_ms, agv_pe3_edge_ms;
// Bins 0..3: PE3:PE2 = 00,01,10,11. Free-running modulo 2^32.
volatile uint32_t agv_idr_samples[4];
volatile uint32_t agv_uart_error_flags, agv_uart_last_isr;
volatile uint32_t agv_rx_bytes, agv_rx_overrun, agv_tx_timeout;
static volatile uint32_t ticks;
static volatile uint8_t head, tail, lost;
static volatile struct { uint32_t ms; uint8_t byte; } queue[256];

void SysTick_Handler(void) { ++ticks; }

uint32_t bench_ms(void) { return ticks; }

// Passive pad observations, independent of USART framing. No GPIO mode changes.
void EXTI2_IRQHandler(void) {
    EXTI->PR1 = EXTI_PR1_PR2;
    if (GPIOE->IDR & (1u << 2)) ++agv_pe2_rises;
    else ++agv_pe2_falls;
    agv_pe2_edge_ms = ticks;
    __DSB();
}

void EXTI3_IRQHandler(void) {
    EXTI->PR1 = EXTI_PR1_PR3;
    if (GPIOE->IDR & (1u << 3)) ++agv_pe3_rises;
    else ++agv_pe3_falls;
    agv_pe3_edge_ms = ticks;
    __DSB();
}

static void observe_pads(void) {
    RCC->APB4ENR |= RCC_APB4ENR_SYSCFGEN;
    (void)RCC->APB4ENR;
    SYSCFG->EXTICR[0] = (SYSCFG->EXTICR[0] & ~(SYSCFG_EXTICR1_EXTI2 | SYSCFG_EXTICR1_EXTI3))
                      | SYSCFG_EXTICR1_EXTI2_PE | SYSCFG_EXTICR1_EXTI3_PE;
    // H723 has a shared pending bit per line; classify by the level at ISR time.
    EXTI->RTSR1 |= EXTI_RTSR1_TR2 | EXTI_RTSR1_TR3;
    EXTI->FTSR1 |= EXTI_FTSR1_TR2 | EXTI_FTSR1_TR3;
    EXTI->PR1 = EXTI_PR1_PR2 | EXTI_PR1_PR3;
    EXTI->IMR1 |= EXTI_IMR1_IM2 | EXTI_IMR1_IM3;
    NVIC_SetPriority(EXTI2_IRQn, 8);
    NVIC_SetPriority(EXTI3_IRQn, 8);
    NVIC_EnableIRQ(EXTI2_IRQn);
    NVIC_EnableIRQ(EXTI3_IRQn);
}

void USART10_IRQHandler(void) {
    uint32_t sr=USART10->ISR;
    agv_uart_last_isr=sr;
    uint32_t errors=sr & (USART_ISR_ORE|USART_ISR_FE|USART_ISR_NE|USART_ISR_PE);
    if (errors) {
        agv_uart_error_flags |= errors;
        USART10->ICR=errors;
        ++agv_rx_overrun;
        lost=1;
    }
    if (sr & USART_ISR_RXNE_RXFNE) {
        uint8_t b=USART10->RDR;
        ++agv_rx_bytes;
        uint8_t next=(uint8_t)(head+1);
        if (next==tail || lost) {
            ++agv_rx_overrun;
            lost=1;
            return;
        }
        queue[head].ms=ticks;
        queue[head].byte=b;
        __DMB();
        head=next;
    }
}

static void sample_pads(void) {
    ++agv_idr_samples[(GPIOE->IDR >> 2) & 3u];
}

static int ready(uint32_t mask) {
    uint32_t start=ticks;
    while (!(USART10->ISR & mask)) {
        sample_pads();
        if (ticks-start >= 5) {
            ++agv_tx_timeout;
            return 0;
        }
    }
    return 1;
}

static int transmit(const uint8_t *data, unsigned size) {
    for (unsigned i=0;i<size;i++) {
        if (!ready(USART_ISR_TXE_TXFNF)) return 0;
        USART10->TDR=data[i];
    }
    return ready(USART_ISR_TC);
}

int bench_send(const uint8_t *ack) {
    return transmit(ack, 12);
}

// Only during the first 3 s after reset. Never resumed, even after tick wrap.
static void startup_marker(void) {
    static unsigned slot;
    uint32_t now = ticks;
    if (slot >= 5) return;
    if (agv_rx_bytes || agv_rx_overrun || now >= 3000) {
        slot = 5;
        return;
    }
    if (now < 750 + 450 * slot) return;
    uint8_t line[] = "AGV_BENCH_V3_1\r\n";
    line[sizeof line - 4] += slot++;
    if (transmit(line, sizeof line - 1)) ++agv_heartbeat_tx;
}

void bench_drain(void) {
    while (lost || head!=tail) {
        if (lost) {
            __disable_irq();
            tail=head;
            lost=0;
            __enable_irq();
            bench_gap();
        } else {
            uint8_t b=queue[tail].byte;
            uint32_t ms=queue[tail].ms;
            ++tail;
            bench_byte(b,ms);
            __DSB();
        }
    }
}

int main(void) {
    // Vendor SystemInit: HSI 64 MHz, AHB/APB2 undivided. No cache or PLL.
    if ((RCC->CFGR & RCC_CFGR_SWS)!=RCC_CFGR_SWS_HSI || (RCC->CR & RCC_CR_HSIDIV))
        for (;;) __WFI();
    SysTick_Config(64000);
    RCC->AHB4ENR |= RCC_AHB4ENR_GPIOEEN;
    RCC->D2CCIP2R &= ~RCC_D2CCIP2R_USART16910SEL;
    RCC->APB2ENR |= RCC_APB2ENR_USART10EN;
    (void)RCC->APB2ENR;
    GPIOE->AFR[0]=(GPIOE->AFR[0] & ~(0xffu<<8)) | (4u<<8) | (11u<<12);
    GPIOE->PUPDR=(GPIOE->PUPDR & ~(15u<<4)) | (1u<<4);
    GPIOE->MODER=(GPIOE->MODER & ~(15u<<4)) | (10u<<4);
    USART10->CR1=0;
    USART10->CR2=0;
    USART10->CR3=USART_CR3_EIE;
    USART10->PRESC=0;
    USART10->BRR=(64000000u+57600u)/115200u;
    NVIC_SetPriority(USART10_IRQn,5);
    NVIC_EnableIRQ(USART10_IRQn);
    USART10->CR1=USART_CR1_UE|USART_CR1_TE|USART_CR1_RE|USART_CR1_RXNEIE_RXFNEIE;
    observe_pads();
    display_init();
    for (;;) {
        sample_pads();
        bench_drain();
        startup_marker();
        display_step();
    }
}
