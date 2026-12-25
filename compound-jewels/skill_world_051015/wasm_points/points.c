// GU 1.4.0 point jewels. Freestanding wasm32: the only imports are the Relink rm ABI.
#include <stdint.h>
#include <stdbool.h>
#include <stdarg.h>
#include "rmod_wasm.h"

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef struct { u32 off, crc, len; const u8 *bytes; } Patch;
typedef struct { int skill,chance,low,high,move; const char *title; } Roll;
typedef struct { int id,kind,item,n,cost,low,high,others[2]; const char *name,*skill,*effect; Roll roll[8]; } Plan;
#include "tables.h"
#define COUNT(a) ((int)(sizeof(a)/sizeof(*(a))))
#define CB(name) RM_EXPORT(#name) void name(int c)
#define LOG(msg) rm_log(0, RM_STR(msg))
#define CHECK(ok) do { if(!(ok)) { rm_log(2,RM_STR("GU wasm error: " #ok)); __builtin_trap(); } } while(0)
static u32 base, extra, message, zone_rows;
static int min(int a,int b) { return a<b?a:b; }
static int max(int a,int b) { return a>b?a:b; }
static bool same(const void *a,const void *b,int n) {
    const u8 *x=a,*y=b;
    while(n--) if(*x++!=*y++) return false;
    return true;
}
static int length(const char *p) { int n=0; while(p[n]) n++; return n; }
static u32 crc32(const u8 *p,int n) {
    static u32 lut[256];
    if(!lut[1]) for(int i=0;i<256;i++) {
        u32 x=i;
        for(int j=0;j<8;j++) x=(x>>1)^((x&1)?0xedb88320:0);
        lut[i]=x;
    }
    u32 v=~0u;
    while(n--) v=lut[(v^*p++)&255]^(v>>8);
    return ~v;
}
static int number(char *p,u32 x) {
    int n=0;
    do { p[n++]='0'+x%10; x/=10; } while(x);
    for(int j=0;j<n/2;j++) { char c=p[j]; p[j]=p[n-j-1]; p[n-j-1]=c; }
    return n;
}
// % is signed decimal, @ unsigned, $ a string. No libc or WASI imports.
static int render(char *buf,int cap,const char *fmt,va_list ap) {
    int n=0;
    for(;*fmt;fmt++) {
        char digits[12]={0}; const char *str=digits;
        if(*fmt=='$') str=va_arg(ap,const char*);
        else if(*fmt=='@') number(digits,va_arg(ap,u32));
        else if(*fmt=='%') {
            int v=va_arg(ap,int);
            if(v<0) { digits[0]='-'; number(digits+1,0u-v); } else number(digits,v);
        } else digits[0]=*fmt;
        while(*str) { CHECK(n<cap-1); buf[n++]=*str++; }
    }
    buf[n]=0; return n;
}
static int format(char *buf,int cap,const char *fmt,...) {
    va_list ap; va_start(ap,fmt); int n=render(buf,cap,fmt,ap); va_end(ap); return n;
}
#define fmt(b,...) format(b,sizeof(b),__VA_ARGS__)
static void report(const char *fmt,...) {
    char buf[401]; va_list ap; va_start(ap,fmt);
    int n=render(buf,sizeof buf,fmt,ap); va_end(ap); rm_log(0,buf,n);
}
static void read(u32 addr,void *out,int n) { CHECK(!rm_guest_read_bytes(addr,out,n)); }
static void write(u32 addr,const void *data,int n) { CHECK(!rm_guest_write_bytes(addr,data,n)); }
static u32 word(u32 p) { u32 v; read(p,&v,4); return v; }
static u16 half(u32 p) { u16 v; read(p,&v,2); return v; }
static int i16(u32 p) { return (int16_t)half(p); }
static u8 byte(u32 p) { u8 v; read(p,&v,1); return v; }
static float real(u32 p) { float v; read(p,&v,4); return v; }
static void put(u32 p,u32 v) { write(p,&v,4); }
static void put16(u32 p,u16 v) { write(p,&v,2); }
static void put8(u32 p,u8 v) { write(p,&v,1); }
static void putf(u32 p,float v) { write(p,&v,4); }
static u32 global(u32 off) { return word(base+off); }
static u32 arg(int c,int i) { return rm_call_arg(c,i); }
static void set_arg(int c,int i,u32 v) { CHECK(!rm_call_set_arg(c,i,v)); }
static void result(int c,u32 v) { CHECK(!rm_call_set_result(c,v)); }
static void next(int c) { CHECK(!rm_call_next(c)); }
static void skip(int c,u32 v) { CHECK(!rm_call_skip(c,v)); }
// The typed ABI reports failure separately from a legitimate UINT32_MAX result.
static bool invoke(u32 addr,const u32 *args,int n,u32 *out) {
    float f; double d;
    return rm_guest_call_fp(addr,args,n,0,0,0,0,out,&f,&d)==1;
}
static u32 guest(u32 off,const u32 *args,int n) {
    u32 out;
    CHECK(invoke(base+off,args,n,&out));
    return out;
}
#define call(off,...) guest(off,(const u32[]){__VA_ARGS__},(int)(sizeof((u32[]){__VA_ARGS__})/4))

static void sigil_frame(void);
static bool block(int c);
static void charge_bottle(u32 a);
#include "hunt.h"
#include "combat.h"
#include "hitzone.h"
#include "ranged.h"
#include "shop.h"
#include "registry.h"
#include "sigils.h"
#include "moves.h"
#include "vacuum.h"
#include "menus.h"
#include "storage.h"

static const int8_t dishes[][4]={{-60,50,7,15},{50,-75,7,15},{-60,-75,7,15}};
CB(meal_stamina) {
    u32 id=arg(c,1);
    if(id<COUNT(dishes)) result(c,dishes[id][1]);
}
CB(meal_apply) {
    u32 id=arg(c,1),owner=global(0x1896c20);
    if(id<COUNT(dishes) && owner) write(owner+32,dishes[id],4);
}
CB(meal_labels) {
    if(arg(c,3)>=COUNT(dishes)) return;
    u32 table=global(0x1838bd4),msg=table?word(table):0;
    if(msg) {
        put(arg(c,1),call(0x55bc7c,msg,19,228));
        put(arg(c,2),call(0x55bc7c,msg,19,231));
    }
}

static const struct { u32 off; int phase; const char *name; int len; } hooks[]={
    {0x19222c,RM_BEFORE,RM_STR("detach_items")},
    {0xb84114,RM_AROUND,RM_STR("item_name")},
    {0x1943d4,RM_AROUND,RM_STR("discover")},
    {0x194408,RM_AROUND,RM_STR("forget")},
    {0x19443c,RM_AROUND,RM_STR("found")},
    {0x194460,RM_BEFORE,RM_STR("reset_found")},
    {0x199ae4,RM_AROUND,RM_STR("sort_box")},
    {0x19a4ec,RM_AFTER,RM_STR("load_box")},
    {0x19a55c,RM_AROUND,RM_STR("save_box")},
    {0x19e0ac,RM_AFTER,RM_STR("load_bag")},
    {0x19e180,RM_AROUND,RM_STR("save_bag")},
    {0x3e6434,RM_AROUND,RM_STR("save_state")},
    {0x4d0788,RM_AFTER,RM_STR("sigil_guard")},
    {0x11d3340,RM_BEFORE,RM_STR("extract_clear")},
    {0x11d3350,RM_AROUND,RM_STR("extract")},
    {0x488fc0,RM_AFTER,RM_STR("shell")},
    {0xe1fe4,RM_AFTER,RM_STR("sigil_stats")},
    {0x54ee98,RM_AROUND,RM_STR("cursor_move")},
    {0x58a924,RM_AROUND,RM_STR("draw_material")},
    {0x6f1ae8,RM_AROUND,RM_STR("smith_ctrl")},
    {0x713db8,RM_AROUND,RM_STR("gear_ctrl")},
    {0x592ffc,RM_AROUND,RM_STR("draw_smith")},
    // Draw after the whole box panel: legacy menus repaint the left column after its inner draw.
    {0x5c1fa4,RM_AFTER,RM_STR("draw_gear")},
    {0x27ca28,RM_AFTER,RM_STR("move_update")},
    {0x2f2ba0,RM_AFTER,RM_STR("move_direction")},
    {0x2b76cc,RM_AFTER,RM_STR("blade")},
    {0xa4fb58,RM_BEFORE,RM_STR("stance_meter")},
    {0x4784b8,RM_BEFORE,RM_STR("pierce")},
    {0x1696fc,RM_AFTER,RM_STR("expand_hit")},
    {0x16abac,RM_AFTER,RM_STR("waves")},
    {0x16b15c,RM_AFTER,RM_STR("unlink_waves")},
    {0x3874e0,RM_AFTER,RM_STR("award")},
    {0x2f80f8,RM_AROUND,RM_STR("fruit_motion")},
    {0x2fafc4,RM_AROUND,RM_STR("fruit_used")},
    {0x4d0788,RM_AFTER,RM_STR("admit")},
    {0xdf824,RM_AFTER,RM_STR("merge")},
    {0x2864d4,RM_AFTER,RM_STR("resist")},
    {0x2f4ee0,RM_AFTER,RM_STR("gather")},
    {0xe0da0,RM_AFTER,RM_STR("party")},
    {0xe3ff8,RM_AFTER,RM_STR("stats")},
    {0x2a59e0,RM_AROUND,RM_STR("recovery")},
    {0x1ab030,RM_AFTER,RM_STR("monnyan")},
    {0x72fa18,RM_AROUND,RM_STR("price")},
    {0x72fb04,RM_AROUND,RM_STR("quote")},
    {0x72f67c,RM_AFTER,RM_STR("shortage")},
    {0x72e294,RM_AROUND,RM_STR("buy")},
    {0x72ef60,RM_AFTER,RM_STR("list_songs")},
    {0x6f2db0,RM_AFTER,RM_STR("orders")},
    {0x6f5064,RM_AROUND,RM_STR("confirm")},
    {0x6fdf14,RM_AROUND,RM_STR("craft")},
    {0xe1fe4,RM_AFTER,RM_STR("attack")},
    {0x29cec4,RM_AROUND,RM_STR("stamina")},
    {0x17885c,RM_AROUND,RM_STR("critical")},
    {0x2a69dc,RM_AFTER,RM_STR("wolf_rank")},
    {0x16c0c0,RM_AROUND,RM_STR("damage")},
    {0x178b00,RM_AROUND,RM_STR("contact")},
    {0x282f58,RM_AFTER,RM_STR("manual")},
    {0x2f2ba0,RM_AROUND,RM_STR("direction")},
    {0x2f0670,RM_AROUND,RM_STR("guard")},
    {0x2f22e8,RM_BEFORE,RM_STR("launch")},
    {0x2ee508,RM_AROUND,RM_STR("settle")},
    {0x178030,RM_AROUND,RM_STR("melee")},
    {0x178660,RM_AROUND,RM_STR("shot")},
    {0xbab60,RM_AFTER,RM_STR("zone")},
    {0x2ad288,RM_AROUND,RM_STR("sharpness")},
    {0x2fec70,RM_AFTER,RM_STR("reload")},
    {0x1182604,RM_AROUND,RM_STR("siege")},
    {0x11828d0,RM_AROUND,RM_STR("siege")},
    {0xe1118,RM_AFTER,RM_STR("siege_count")},
    {0x1187aec,RM_AROUND,RM_STR("kneel")},
    {0x2ad4f4,RM_AROUND,RM_STR("magazine")},
    {0x3016f0,RM_AROUND,RM_STR("ammo")},
    {0x11b7674,RM_BEFORE,RM_STR("bow_threshold")},
    {0x11b88cc,RM_AROUND,RM_STR("bow_charge")},
    {0x4784b8,RM_AROUND,RM_STR("release")},
    {0x11b7af4,RM_BEFORE,RM_STR("coating")},
    {0x1a6168,RM_AFTER,RM_STR("meal_stamina")},
    {0x1a5d5c,RM_AFTER,RM_STR("meal_apply")},
    {0x1a737c,RM_AFTER,RM_STR("meal_labels")},
};
static bool start(void) {
    if(global(0x3874e0)!=0xe92d4ff0 || global(0x3874e4)!=0xe24dd014 || global(0x388648)!=0xe3a00000) return false;
    bool meals=!(rm_romfs_exists(RM_STR("nativeNX/plugins/custom_meals.nro"))==1 && global(0x736394)!=0xe5d0200d);
    const Patch *sets[]={levels,meal_patch,facility};
    int counts[]={COUNT(levels),meals,split?0:COUNT(facility)};
    int patches[COUNT(levels)+COUNT(facility)+1],handles[COUNT(hooks)+3],i=0,j=0;
    for(int k=0;k<3;k++) for(int l=0;l<counts[k];l++) {
        const Patch *p=sets[k]+l;
        u8 raw[64]; read(base+p->off,raw,p->len);
        if(crc32(raw,p->len)!=p->crc) { report("GU version/patch conflict at offset %",p->off); return false; }
    }
    init_shop(); setup_weapons();
    const char *names[]={"levels","meal_patch","facility"};
    for(int k=0;k<3;k++) for(int l=0;l<counts[k];l++) {
        const Patch *p=sets[k]+l;
        int id=rm_patch_add(base+p->off,p->bytes,p->len,names[k],length(names[k]));
        if(id<1) goto rollback;
        patches[i++]=id;
    }
    for(int k=split?7:0;k<COUNT(hooks)-(meals?0:3);k++) {
        if(hooks[k].off==0xa4fb58 && !query) continue;
        int priority=hooks[k].off==0xe1fe4 && hooks[k].len==11?2:0;
        int id=rm_hook_add_addr(base+hooks[k].off,hooks[k].phase,priority,hooks[k].name,hooks[k].len,0);
        if(id<1) { report("GU hook unavailable: $",hooks[k].name); goto rollback; }
        handles[j++]=id;
    }
    handles[j]=rm_hook_add(RM_STR("game.hit"),RM_BEFORE,0,RM_STR("capture_hit"),0);
    if(handles[j]<1) goto rollback;
    j++;
    handles[j]=rm_hook_add(RM_STR("game.hit.damage"),RM_BEFORE,0,RM_STR("hit_damage"),0);
    if(handles[j]<1) goto rollback;
    j++;
    handles[j]=rm_hook_add(RM_STR("game.hit.settle"),RM_AFTER,0,RM_STR("hit_settle"),0);
    if(handles[j]<1) goto rollback;
    j++;
    if(rm_event_add(RM_STR("host.frame"),0,RM_STR("frame"))<1) goto rollback;
    if(!split) report("facility: % managed patches",COUNT(facility));
    report("levels: % managed patches",COUNT(levels));
    if(!meals) LOG("GU meals: legacy owner");
    else LOG("meal_patch: 1 managed patches");
    LOG("G/EX ticket rewards ready"); LOG("FZ: fruit and song ready"); LOG("FZ: ticket shop 16235");

    return true;
rollback:
    while(j) rm_hook_remove(handles[--j]);
    while(i) rm_patch_remove(patches[--i]);
    return false;
}
CB(registry) {
    static bool ready,failed;
    if(failed) return;
    if(!ready) split=rm_romfs_exists(RM_STR("nativeNX/plugins/mhgu-sdk.nro"))==1;
    if(!setup_items(arg(c,0)) || (!ready && !start())) {
        failed=true;
        rm_log(2,RM_STR("GU WASM setup failed; exit without saving"));
        rm_notify(RM_STR("点数珠"),RM_STR("接口或道具表冲突，请退出并检查模组，不要保存。"));
        return;
    }
    if(!split) {
        put(object+108,item_rows); put(object+100,limit);
        LOG("Frontier registry: 543 items, 7513 decoration rows");
    } else LOG("Frontier registry: split, 514 RM items, legacy SDK table, 7513 decoration rows");
    if(!ready) LOG("GU skills ready (WASM)");
    ready=true;
}
RM_EXPORT("rmod_init") int rmod_init(void) {
    base=rm_game_base();
    if(base!=0x200000 || !parse_items()) return 1;
    copy=rm_guest_alloc(96+16*384+84); if(!copy) return 3;
    rows=copy+36; materials=copy+96+16*384;
    if(rm_asset_size(RM_STR("recipes.bin"))!=sizeof recipes ||
       rm_asset_read(RM_STR("recipes.bin"),recipes,sizeof recipes)!=sizeof recipes ||
       crc32((const u8*)recipes,sizeof recipes)!=recipe_crc) return 2;
    extra=rm_guest_alloc(4); message=rm_guest_alloc(256); zone_rows=rm_guest_alloc(16*16);
    if(!extra || !message || !zone_rows) return 3;
    return rm_hook_add_addr(base+0x19355c,RM_AFTER,1,RM_STR("registry"),0)<1?4:0;
}
