/* Matching local reference for the hook benchmark. Contains no product integration. */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <ctype.h>
#include <inttypes.h>

static uint32_t table[256];

static int decimal(const char *s, size_t limit) {
    size_t n=strlen(s);
    if (!n || n>limit) return 0;
    for(size_t i=0; i<n; i++) if(!isdigit((unsigned char)s[i])) return 0;
    return 1;
}

int main(void) {
    for(unsigned int i=0; i<256; i++) {
        uint32_t x=i;
        for(int k=0;k<8;k++) x=(x>>1)^((x&1)?UINT32_C(0xedb88320):0);
        table[i]=x;
    }
    char line[16448];
    while(fgets(line,sizeof(line),stdin)) {
        size_t n=strlen(line);
        while(n && (line[n-1]=='\n' || line[n-1]=='\r')) line[--n]=0;
        char *remaining=strchr(line,' ');
        char *age=remaining?strchr(remaining+1,' '):NULL;
        char *payload=age?strchr(age+1,' '):NULL;
        if(!payload) { puts("invalid"); fflush(stdout); continue; }
        *remaining++=0; *age++=0; *payload++=0;
        if(!decimal(line,16)||!decimal(remaining,5)||!decimal(age,5)) {
            puts("invalid"); fflush(stdout); continue;
        }
        int r=atoi(remaining), a=atoi(age);
        const char *status=(a>30 || r>100)?"unknown":r<=10?"warn":"ok";
        uint32_t x=UINT32_C(0xffffffff);
        for(const unsigned char *p=(unsigned char*)payload;*p;p++)
            x=table[(x^*p)&255]^(x>>8);
        printf("%s %s %08" PRIx32 "\n",line,status,x^UINT32_C(0xffffffff));
        fflush(stdout);
    }
    return ferror(stdin)?1:0;
}
