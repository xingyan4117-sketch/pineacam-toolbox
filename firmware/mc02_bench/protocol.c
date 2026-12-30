#include <stdint.h>
#include <string.h>

volatile uint32_t agv_rx_frames_valid, agv_rx_crc_err, agv_rx_format_err;
volatile uint32_t agv_rx_accepted, agv_rx_rejected, agv_ack_tx;
volatile uint8_t agv_last_seq, agv_last_status, agv_last_frame[17];
static uint8_t frame[17], used;
static uint32_t previous;
extern int bench_send(const uint8_t *ack);

static uint16_t crc(const uint8_t *p, unsigned n) {
    uint16_t c = 0xffff;
    while (n--) {
        c ^= *p++ << 8;
        for (int i=0; i<8; ++i)
            c = (uint16_t)((c << 1) ^ ((c & 0x8000) ? 0x1021 : 0));
    }
    return c;
}

static int16_t le(const uint8_t *p) {
    return (int16_t)(p[0] | (p[1]<<8));
}

static uint8_t classify(const uint8_t *p) {
    if (p[2]!=1) return 1;
    int x=le(p+5), y=le(p+7), z=le(p+9);
    int zero = !x && !y && !z && !p[11];
    if (p[13] || p[12]>15 || p[11]>20 || x < -3000 || x>3000 ||
        y < -3000 || y>3000 || z < -3140 || z>3140) return 2;
    if (p[4]==4) return zero && p[12]==3 ? 3 : 2;
    if (p[4]!=1) return 2;
    return zero && p[12]==6 ? 0 : 3;
}

static void reply(void) {
    uint8_t s = classify(frame);
    if (s==0 || s==3) ++agv_rx_frames_valid;
    else ++agv_rx_format_err;
    if (!s) ++agv_rx_accepted;
    else ++agv_rx_rejected;
    agv_last_seq=frame[3];
    agv_last_status=s;
    for (unsigned i=0;i<17;i++) agv_last_frame[i]=frame[i];
    uint32_t n=agv_rx_frames_valid;
    uint8_t a[12]={0x5a,0xa5,1,frame[3],s,n,n>>8,n>>16,n>>24,0,0,0xa5};
    uint16_t c=crc(a+2,7);
    a[9]=c;
    a[10]=c>>8;
    if (bench_send(a)) ++agv_ack_tx;
}

void bench_gap(void) {
    if (used) ++agv_rx_format_err;
    used=0;
}

void bench_byte(uint8_t b, uint32_t ms) {
    if (ms-previous >= 20) bench_gap();
    previous=ms;
    if (!used && b!=0xa5) return;
    frame[used++]=b;
    if (used==2 && b!=0x5a) {
        ++agv_rx_format_err;
        used=(b==0xa5);
    }
    if (used!=17) return;
    if (frame[16]!=0x5a) ++agv_rx_format_err;
    else if (crc(frame+2,12)!=(uint16_t)le(frame+14)) ++agv_rx_crc_err;
    else {
        reply();
        used=0;
        return;
    }
    // Preserve the longest suffix that can still start a frame.
    for (unsigned i=1;i<17;i++) {
        if (frame[i]==0xa5 && (i==16 || frame[i+1]==0x5a)) {
            used=17-i;
            memmove(frame,frame+i,used);
            return;
        }
    }
    used=0;
}
