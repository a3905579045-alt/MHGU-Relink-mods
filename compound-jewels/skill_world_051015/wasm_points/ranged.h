static bool gun(void) { int w=kind(); return w==4 || w==6; }
static bool rapid(u32 a) { return live(a) && (has(349)||has(354)); }
static int row(u32 a) {
    u32 rows=word(s.h.e+1060),id=word(a+11128);
    return byte(a+11136)<50 && id<74 && rows?byte(rows+12*id+4):0;
}
CB(reload) {
    u32 a=arg(c,0);
    if(rapid(a) && gun() && (row(a)&1)) {
        int n=byte(a+11140);
        if(n>0 && n<=13) put8(a+11140,2*n);
    }
}
static u32 siege_actor,kneeling;
CB(siege) {
    u32 old=siege_actor,a=arg(c,0);
    siege_actor=rapid(a) && kind()==4?a:0;
    int rc=rm_call_next(c); siege_actor=old; CHECK(!rc);
}
CB(siege_count) {
    if(siege_actor && (row(siege_actor)&5)==5) {
        u32 v=rm_call_result(c); result(c,v>=16384?32767:v*2);
    }
}
static bool saved(u32 a) { return live(a) && has(350) && half(a+0x2522)%100<30; }
CB(kneel) {
    u32 prev=kneeling; kneeling=arg(c,0);
    int rc=rm_call_next(c); kneeling=prev; CHECK(!rc);
}
CB(magazine) {
    u32 a=arg(c,0);
    if(arg(c,1)!=~0u || !saved(a) || !gun() || call(0x3a5ed0,global(0x188ad90),5,1) || call(0x2fef48,a,byte(a+11136))==100) { next(c); return; }
    if(kneeling==a && i16(a+0x3326)>0) put16(a+0x3326,half(a+0x3326)+1);
    skip(c,a+0x2b80);
}
CB(ammo) {
    if(arg(c,2)==~0u && saved(arg(c,0)) && (gun() || kind()==10)) skip(c,1); else next(c);
}
CB(bow_threshold) {
    if(rapid(arg(c,0)) && kind()==10 && arg(c,1)<256) set_arg(c,1,arg(c,1)|0x80000000u);
}
CB(bow_charge) {
    u32 a=arg(c,0);
    if(!rapid(a) || kind()!=10) { next(c); return; }
    u32 p=a+0x2b74;
    float elapsed=real(p);
    if(!(elapsed>0 && elapsed<65536)) { next(c); return; }
    double scaled=elapsed/0.85;
    int boundary=(int)scaled+1;
    if((float)(boundary*0.85)<=elapsed) scaled=boundary;
    putf(p,scaled); int rc=rm_call_next(c); putf(p,elapsed); CHECK(!rc);
}
typedef struct { u32 a,k; int paid; } Release;
static Release *arrow;
CB(release) {
    u32 p=arg(c,1);
    if(!p || word(p)!=base+0x17619e8 || word(p+4)!=52 || half(p+20) || byte(p+16)==4) { next(c); return; }
    u32 a=word(p+12),k=word(p+28);
    if(!live(a) || kind()!=10 || !has(347) || k>11) { next(c); return; }
    Release *prev=arrow,r={a,k,-1}; arrow=&r;
    int rc=rm_call_next(c); arrow=prev; CHECK(!rc);
}
CB(coating) {
    Release *r=arrow;
    if(!r || arg(c,0)!=r->a || arg(c,2)!=r->k || arg(c,5)==4) return;
    if(r->paid<0) {
        r->paid=0;
        u32 a=r->a,vt=word(a),check=word(vt+440);
        if(call(check-base,a,check,0x2000,0)) return;
        u32 p=call(0x287fec,a,byte(a+11136),0),id=r->k==11?254:208+r->k;
        if(!p || half(p)!=id || half(p+2)<2) return;
        int n=half(p+2);
        call(word(vt+864)-base,a,id,-1,1,0);
        r->paid=half(p)==id && half(p+2)==n-1;
    }
    if(r->paid) set_arg(c,2,r->k+256);
}
