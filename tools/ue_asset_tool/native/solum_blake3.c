/* Optional scalar BLAKE3 fast path for large verified UE payloads.
 * The Python implementation remains the correctness fallback. No SIMD/ABI deps.
 */
#include <stddef.h>
#include <stdint.h>
#include <string.h>

static const uint32_t IV[8] = {0x6A09E667u,0xBB67AE85u,0x3C6EF372u,0xA54FF53Au,
                                0x510E527Fu,0x9B05688Cu,0x1F83D9ABu,0x5BE0CD19u};
static const unsigned P[16] = {2,6,3,10,7,0,4,13,1,11,12,5,9,14,15,8};
enum {CHUNK_START=1,CHUNK_END=2,PARENT=4,ROOT=8};
typedef struct { uint32_t cv[8], block[16], flags, length; uint64_t counter; } Output;

static uint32_t rotr(uint32_t x, unsigned n) { return (x>>n)|(x<<(32-n)); }
static void g(uint32_t *s,unsigned a,unsigned b,unsigned c,unsigned d,uint32_t x,uint32_t y) {
    s[a]+=s[b]+x; s[d]=rotr(s[d]^s[a],16); s[c]+=s[d]; s[b]=rotr(s[b]^s[c],12);
    s[a]+=s[b]+y; s[d]=rotr(s[d]^s[a],8); s[c]+=s[d]; s[b]=rotr(s[b]^s[c],7);
}
static void round7(uint32_t *s,const uint32_t *m) {
    g(s,0,4,8,12,m[0],m[1]); g(s,1,5,9,13,m[2],m[3]);
    g(s,2,6,10,14,m[4],m[5]); g(s,3,7,11,15,m[6],m[7]);
    g(s,0,5,10,15,m[8],m[9]); g(s,1,6,11,12,m[10],m[11]);
    g(s,2,7,8,13,m[12],m[13]); g(s,3,4,9,14,m[14],m[15]);
}
static void compress(const uint32_t *cv,const uint32_t *block,uint64_t counter,
                     uint32_t length,uint32_t flags,uint32_t out[16]) {
    uint32_t s[16],m[16],next[16]; unsigned i,j;
    memcpy(s,cv,32); memcpy(s+8,IV,16);
    s[12]=(uint32_t)counter; s[13]=(uint32_t)(counter>>32); s[14]=length; s[15]=flags;
    memcpy(m,block,64);
    for(i=0;i<7;i++) {
        round7(s,m);
        if(i<6) { for(j=0;j<16;j++) next[j]=m[P[j]]; memcpy(m,next,64); }
    }
    for(i=0;i<8;i++) { out[i]=s[i]^s[i+8]; out[i+8]=s[i+8]^cv[i]; }
}
static void words(const uint8_t *src,size_t len,uint32_t out[16]) {
    size_t i; memset(out,0,64);
    for(i=0;i<len;i++) out[i>>2]|=(uint32_t)src[i]<<((i&3)*8);
}
static Output chunk_output(const uint8_t *src,size_t len,uint64_t counter) {
    Output o; uint32_t cv[8],w[16],result[16]; size_t blocks=(len+63)/64,i,n;
    if(blocks==0) blocks=1;
    memcpy(cv,IV,32);
    for(i=0;i<blocks;i++) {
        n=len-i*64; if(n>64) n=64;
        words(src+i*64,n,w);
        o.flags=(i==0?CHUNK_START:0)|(i+1==blocks?CHUNK_END:0);
        if(i+1==blocks) {
            memcpy(o.cv,cv,32); memcpy(o.block,w,64);
            o.counter=counter; o.length=(uint32_t)n;
            return o;
        }
        compress(cv,w,counter,(uint32_t)n,o.flags,result);
        memcpy(cv,result,32);
    }
    return o;
}
static void chaining(const Output *o,uint32_t cv[8]) {
    uint32_t result[16];
    compress(o->cv,o->block,o->counter,o->length,o->flags,result);
    memcpy(cv,result,32);
}
static Output parent_output(const uint32_t left[8],const uint32_t right[8]) {
    Output o; memcpy(o.cv,IV,32); memcpy(o.block,left,32); memcpy(o.block+8,right,32);
    o.counter=0; o.length=64; o.flags=PARENT; return o;
}
int solum_blake3_32(const uint8_t *data,size_t len,uint8_t digest[32]) {
    uint32_t stack[64][8],cv[8],result[16];
    size_t chunks=(len+1023)/1024,i,depth=0,remaining;
    Output o;
    if(!data || !digest) return -1;
    if(chunks==0) chunks=1;
    for(i=0;i+1<chunks;i++) {
        o=chunk_output(data+i*1024,1024,i); chaining(&o,cv);
        remaining=i+1;
        while((remaining&1)==0) {
            uint32_t merged[8];
            if(depth==0) return -2;
            o=parent_output(stack[--depth],cv); chaining(&o,merged);
            memcpy(cv,merged,32); remaining>>=1;
        }
        if(depth>=64) return -3;
        memcpy(stack[depth++],cv,32);
    }
    o=chunk_output(data+(chunks-1)*1024,len-(chunks-1)*1024,chunks-1);
    while(depth) { chaining(&o,cv); o=parent_output(stack[--depth],cv); }
    compress(o.cv,o.block,0,o.length,o.flags|ROOT,result);
    for(i=0;i<8;i++) for(unsigned b=0;b<4;b++) digest[4*i+b]=(uint8_t)(result[i]>>(8*b));
    return 0;
}
