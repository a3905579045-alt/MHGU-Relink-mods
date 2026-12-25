// FRM2 indexes offsets, not pointers into the game's inventory. Mixed installs only verify shared rows.
enum { limit=0xc402, vanilla=2991, item_count=543, box_size=2300 };
static u8 frm[80254],acquired[limit];
static u16 ids[item_count];
static u32 offsets[limit],item_rows,original,object,pool;
static u32 get32(const u8 *p) { u32 x; __builtin_memcpy(&x,p,4); return x; }
static u16 get16(const u8 *p) { u16 x; __builtin_memcpy(&x,p,2); return x; }
static bool valid(u32 id) { return id<limit && offsets[id]; }
static bool owned(u32 id) { return id<=ticket && valid(id); }
static bool parse_items(void) {
    int end=sizeof frm-4,p=6,n=0;
    if(rm_asset_size(RM_STR("levels.bin"))!=sizeof frm || rm_asset_read(RM_STR("levels.bin"),frm,sizeof frm)!=sizeof frm ||
       !same(frm,"FRM2",4) || get16(frm+4)!=item_count || crc32(frm,end)!=get32(frm+end)) return false;
    for(int i=0;i<item_count;i++) {
        if(p+52>end) return false;
        u32 id=get32(frm+p+4);
        if(id<vanilla || id>=limit || offsets[id]) return false;
        ids[i]=id; offsets[id]=p; n+=owned(id); p+=52;
        for(int j=0;j<4;j++) {
            int start=p;
            while(p<end && frm[p]) p++;
            if(p==end || p==start || p-start>=1024) return false;
            p++;
        }
    }
    return p==end && n==514;
}
static bool setup_items(u32 mgr) {
    if(!mgr) return false;
    u32 items=word(mgr+28),deco=word(mgr+44);
    if(!items || !deco || word(deco+100)!=7513) return false;
    u32 src=word(items+108),size=word(items+100),vt=base+0x173ed80;
    if(!src || word(src)!=vt) return false;
    if(split) {
        if(size<=ticket || size>65536) return false;
        for(int i=0;i<item_count;i++) if(owned(ids[i])) {
            u8 raw[52]; read(src+ids[i]*56+4,raw,52);
            if(!same(raw,frm+offsets[ids[i]],52)) { report("Frontier registry: conflicting item %",ids[i]); return false; }
        }
        return true;
    }
    if(src==item_rows) return true;
    if(size!=vanilla) return false;
    if(!item_rows) {
        u32 p=rm_guest_alloc(8+56*limit); pool=rm_guest_alloc(sizeof frm);
        if(!p || !pool) return false;
        item_rows=p+8; put(p,56); put(p+4,limit); inventory(pool,frm,sizeof frm,true);
        u32 blank[72*14]={0};
        for(int i=0;i<72;i++) blank[i*14]=vt;
        for(int i=vanilla;i<limit;i+=72) write(item_rows+56*i,blank,56*min(72,limit-i));
        for(int i=0;i<item_count;i++) write(item_rows+ids[i]*56+4,frm+offsets[ids[i]],52);
    }
    u8 raw[4096];
    for(int i=0;i<vanilla*56;i+=4096) {
        int n=min(4096,vanilla*56-i); read(src+i,raw,n); write(item_rows+i,raw,n);
    }
    original=src; object=items;
    return true;
}
CB(detach_items) {
    if(object && arg(c,0)==object && word(object+108)==item_rows) {
        put(object+108,original); put(object+100,vanilla); object=0;
    }
}
CB(item_name) {
    u32 msg=arg(c,0),idx=arg(c,1);
    if(!msg || msg!=global(0x18583ac) || !valid(idx/2)) { next(c); return; }
    u32 sys=global(0x188ca48),off=offsets[idx/2]+52;
    int part=(idx&1)+(sys && byte(sys+165)==7?2:0);
    while(part--) off+=length((const char*)frm+off)+1;
    skip(c,pool+off);
}
static void discovery(int c,int op) {
    u32 id=arg(c,1);
    if(id<vanilla) { next(c); return; }
    if(valid(id) && op!=2) acquired[id]=op;
    skip(c,op==2?(valid(id) && acquired[id]):arg(c,0));
}
CB(discover) { discovery(c,1); }
CB(forget) { discovery(c,0); }
CB(found) { discovery(c,2); }
CB(reset_found) { (void)c; __builtin_memset(acquired,0,sizeof acquired); }
CB(sort_box) {
    static u32 totals[65536],preview[box_size];
    static u64 sorted[box_size];
    u32 box=arg(c,0); int size=call(0x198f04);
    if(size<=0 || size>box_size) { skip(c,0); return; }
    inventory(box+26,preview,size*4,false);
    bool custom=false; __builtin_memset(totals,0,sizeof totals);
    for(int i=0;i<size;i++) {
        u16 id=preview[i]; custom|=id>=vanilla;
        if(id) totals[id]+=preview[i]>>16;
    }
    if(!custom) { next(c); return; }
    int n=0;
    for(int id=1;id<65536 && n<=size;id++) if(totals[id]) {
        u64 key=id<limit?half(item_rows+56*id+16):65535;
        for(int left=totals[id];left>0;left-=99) {
            if(n==size) { n++; break; }
            u64 v=key<<32|(u32)(99-min(left,99))<<16|id;
            int j=n++; while(j && sorted[j-1]>v) { sorted[j]=sorted[j-1]; j--; }
            sorted[j]=v;
        }
    }
    if(n<=size) for(int i=0;i<size;i++) preview[i]=i<n?(u16)sorted[i]|((99-(u16)(sorted[i]>>16))<<16):0;
    inventory(box+9226,preview,size*4,true); __builtin_memset(preview,255,size*2); inventory(box+18426,preview,size*2,true);
    skip(c,0);
}
