// Frontier item 16235 is the only currency. Snapshot both inventories before committing.
static bool split;
static void inventory(u32 p,void *buf,int n,bool store) {
    for(int i=0;i<n;i+=4096) {
        int len=min(4096,n-i);
        if(store) write(p+i,(u8*)buf+i,len); else read(p+i,(u8*)buf+i,len);
    }
}
static bool waived(void) {
    u8 buf[256];
    if(global(0x54fec0)!=0xe0800005) return true;
    read(base+0x54ff2c,buf,256);
    if(crc32(buf,256)!=0x90dc0b9e) return true;
    read(base+0x6fdf1c,buf,120);
    return crc32(buf,120)!=0x1ff0eb4b;
}
typedef struct { int id,n,bag,box; } Bill;
static u32 pouch(void) { return global(0x18584b8); }
static u32 chest(void) { return global(0x1858438); }
static u32 player(void) { return global(0x1897f78); }
static Bill stock(int id,int n) { return (Bill){id,n,call(0x19c21c,pouch(),id),call(0x199048,chest(),id)}; }
static int have(int id) { Bill b=stock(id,0); return b.bag+b.box; }
static bool reconcile(int id,int wanted) {
    u32 box=chest();
    int diff=(int)call(0x199048,box,id)-wanted;
    if(diff>0) call(0x1995b4,box,id,diff);
    else if(diff<0) call(0x1990dc,box,id,-diff,0);
    return (int)call(0x199048,box,id)==wanted;
}
static bool pay(Bill *bill,int count,int item,int mode,u32 price) {
    u32 bag=pouch(),box=chest(),p=player();
    if(!bag || !box || (price && (!p || word(p+36)<price))) return false;
    u32 money=price?word(p+36):0,rv;
    u8 a[128],b[9200];
    inventory(bag+26,a,128,false); inventory(box+26,b,9200,false);
    bool frozen=false;
    Bill prior={0};
    if(item) {
        prior=stock(item,1);
        if(!invoke(base+(mode?0x1990dc:0x19b7fc),(u32[]){mode?box:bag,item,1,0},4,&rv)) goto refund;
        Bill now=stock(item,1);
        if(now.bag!=prior.bag+(!mode) || now.box!=prior.box+(mode==2)) goto refund;
    }
    for(int i=0;i<count;i++) {
        Bill line=bill[i]; int take=min(line.bag,line.n);
        if(price) {
            if(!invoke(base+0x54ff80,(u32[]){line.id,line.n},2,&rv)) goto refund;
        } else {
            if(take && !invoke(base+0x19b7fc,(u32[]){bag,line.id,-take,0},4,&rv)) goto refund;
            if(line.n>take && !invoke(base+0x1995b4,(u32[]){box,line.id,line.n-take},3,&rv)) goto refund;
        }
        Bill now=stock(line.id,0);
        if(now.bag!=line.bag-take || now.box!=line.box-(line.n-take)) {
            frozen=price && allow_free && now.bag==line.bag && now.box==line.box;
            goto refund;
        }
    }
    if(price && (!invoke(base+0x523150,(u32[]){p,-price},2,&rv) || word(p+36)!=money-price)) goto refund;
    return true;
refund:
    if(price && word(p+36)!=money) put(p+36,money);
    inventory(bag+26,a,128,true); inventory(box+26,b,9200,true);
    u8 verify[9200]; inventory(bag+26,verify,128,false);
    bool ok=same(a,verify,128); inventory(box+26,verify,9200,false); ok&=same(b,verify,9200);
    if(item) ok&=reconcile(item,prior.box);
    for(int i=0;i<count;i++) {
        ok&=reconcile(bill[i].id,bill[i].box);
        Bill after=stock(bill[i].id,0);
        ok&=after.bag==bill[i].bag && after.box==bill[i].box;
    }
    if(!ok) { rm_notify(RM_STR("工房"),RM_STR("道具箱回退失败，请退出，不要保存。")); return false; }
    return frozen && pay(0,0,item,mode,price);
}
static bool in_group(int group,u32 id) {
    for(const u32 *p=tasks[group];*p;p++) if(*p==id) return true;
    return false;
}
CB(award) {
    u32 owner=arg(c,0);
    if(!owner || word(owner+56) || word(owner+96)!=48) return;
    u32 grid=word(owner+92),q=global(0x188ad90);
    if(!grid || !q || call(0x3a5ed0,q,2,1)!=1) return;
    u32 d=word(q+164);
    if(!d) return;
    u32 id=word(d+8),target=byte(d+27);
    if(id<10000 || byte(d+15)!=5 || !byte(d+14) || byte(d+12)==3 || target==5 || target==6 || target==11) {
        report("excluded quest=%",id); return;
    }
    u32 players=global(0x1885b58),scene=global(0x188ca48);
    if(!players || !scene) return;
    u32 e=call(0x275a30,players);
    if(!e) return;
    int w=byte(e+1236);
    if(w==5 || w==15 || w>18) return;
    if(!registered(ticket) || byte(call(0x194228,global(0x18583a8),ticket)+24)!=36) {
        LOG("missing or conflicting item 16235; check item service and jewel pack"); return;
    }
    int pick=16,empty=-1;
    for(int i=0;i<48;i++) {
        u32 val=word(grid+4*i);
        if((u16)val==ticket) return;
        if(!val) { if(i<24 || empty<0) empty=i; } else if(i>=pick && i<24) pick=i+1;
    }
    if(empty<0) return;
    if(pick<24) empty=pick;
    int n=0;
    if((byte(d+13)==11 && byte(d+14)==116) || in_group(2,id)) n=10+call(0x3f8344,scene)%11;
    n+=5+call(0x3f8344,scene)%6;
    put(grid+4*empty,ticket+(n<<16));
    if(!byte(owner+140)) put8(owner+140,1);
    report("quest=% slot=% ticket=% x%",id,empty,ticket,n);
}
static u32 draw(u32 mgr,u32 n) {
    u32 r; do { r=call(0x1c8b00,mgr); } while(r>=~0u-~0u%n);
    return r%n;
}
CB(monnyan) {
    u32 o=arg(c,0),m=global(0x185a270),slots=word(o+360);
    if(!m || byte(m+192)!=2 || !slots || word(o+364)!=48) return;
    u32 empty[2],pool[31]; int n=0,k=0;
    for(int i=0;i<48;i++) {
        u32 p=slots+4*i;
        if(fruit(half(p))) return;
        if(n<2 && !word(p)) empty[n++]=p;
    }
    if(!n) return;
    for(int i=16101;i<=16131;i++) if(registered(i)) pool[k++]=i;
    if(!k) return;
    n=min(n,draw(m,100)<3?2:1);
    for(int i=0;i<n;i++) { u32 id=pool[draw(m,k)]; put(empty[i],65536+id); report("FZ: MonNyan fruit %",id); }
}
static int exchange(u32 o,int id,bool commit) {
    int mode=half(o+132);
    if(!offered(id) || (mode!=0 && mode!=2) || !pouch() || !chest() || !registered(id)) return 32;
    if((int)call(0x54fe48,id,mode)<=0 || !registered(ticket)) return 32;
    Bill b=stock(ticket,1);
    bool free=allow_free && waived();
    if(!free && b.bag+b.box<1) return 4;
    if(commit) {
        if(!pay(&b,!free,id,mode,0)) return 32;
        report(free?"FZ: exchanged song % free":"FZ: exchanged song %",id);
    }
    return 0;
}
CB(price) { if(offered(arg(c,1))) skip(c,0); else next(c); }
CB(quote) {
    u32 id=arg(c,1);
    if(offered(id)) skip(c,arg(c,2)==1?exchange(arg(c,0),id,false):32); else next(c);
}
CB(shortage) {
    u32 o=arg(c,0),slot=byte(o+73),r=o+1200+slot*12;
    if(slot>=8 || half(r+2)!=4 || !offered(half(r+4))) return;
    u32 sys=global(0x188ca48);
    static const char chs[]="请选择要购买的道具。\r\n<COL FF0000FF>（票数不足）</COL>";
    static const char cht[]="請選擇要購買的道具。\r\n<COL FF0000FF>（票數不足）</COL>";
    if(sys && byte(sys+165)==7) write(message,cht,sizeof cht); else write(message,chs,sizeof chs);
    call(0x65e5bc,4,0,1,14,0,1,message);
}
CB(buy) {
    u32 o=arg(c,0),id=half(o+166),input=global(0x188c670);
    if(byte(o+5)!=4 || !offered(id) || byte(o+136) || !input || (word(input+27644)&0x6000)!=0x2000) { next(c); return; }
    int slot=byte(o+73);
    bool ok=slot<8 && half(o+1204+slot*12)==id && half(o+1662)==1 && !exchange(o,id,true);
    put8(o+1660,0); put(o+1672,0); put(o+160,1); put8(o+5,1);
    call(0x65cbc4,o,4); call(0x54ecc0,o+60,0); call(0x72f67c,o); call(0x72f13c,o); call(0x54f260,0,ok?10:3);
    skip(c,0);
}
CB(list_songs) {
    u32 o=arg(c,0),t=word(o+152),n=half(o+80),mode=half(o+132);
    if(rm_call_result(c)!=1 || !t || word(t+100)!=73 || n<8 || n>73 || byte(o+74)!=8 || (mode && mode!=2)) return;
    for(int id=16201;id<=16234;id++) if(registered(id)) {
        put16(o+174+2*n,id); put16(o+686+2*n,73+id-16201); n++;
    }
    call(0x54ee34,o+60,n,3);
}
typedef struct { u16 id,idx; u32 price; struct { u16 id,n; } mats[4]; } Recipe;
_Static_assert(sizeof(Recipe)==24,"recipe layout");
static Recipe recipes[COUNT(gates)],alt;
static bool selected;
static const char *find(const char *p,const char *key) {
    for(;*p;p++) {
        int j=0; while(key[j] && p[j]==key[j]) j++;
        if(!key[j]) return p+j;
    }
    return 0;
}
static const char *spaces(const char *p) { while(*p==' ' || (*p>=9 && *p<=13)) p++; return p; }
static void init_shop(void) {
    if(!split || rm_romfs_exists(RM_STR("nativeNX/table/item/dalamadur.json"))!=1) return;
    static char buf[32769];
    int n=rm_romfs_read(RM_STR("nativeNX/table/quest/dalamadur.json"),buf,32768);
    if(n<=0) return;
    buf[n]=0;
    const char *p=buf;
    while((p=find(p,"\"quest_id\""))) {
        p=spaces(p);
        if(*p!=':') continue;
        p=spaces(p+1);
        if(p+8<=buf+n && same(p,"14000007",8) && (p[8]<'0'||p[8]>'9')) {
            alt=recipes[357-242];
            CHECK(alt.id==3317 && alt.idx==357 && alt.mats[2].id==41372 && alt.mats[3].id==41371);
            alt.mats[2].id=41381; alt.mats[3].id=41380;
            return;
        }
    }
}
static void select_serpent(u32 t) {
    selected=false;
    u32 rows=word(t+108),m=global(0x18583a8);
    if(!rows || !m || !pouch() || !chest()) return;
    u32 r=rows+20*alt.idx,p=r+12;
    if(half(r+4)!=3317) return;
    u32 old=41372u|(41371u<<16),replacement=41381u|(41380u<<16),cur=word(p);
    if(cur!=old && cur!=replacement) return;
    for(int i=2;i<4;i++) {
        u32 id=alt.mats[i].id,item=call(0x194228,m,id);
        if(!item || word(item+8)!=id) return;
    }
    selected=have(41372)<2 || have(41371)<1;
    if(cur!=(selected?replacement:old)) put(p,selected?replacement:old);
    if(selected) LOG("GU recipe 3317: 41381 x2 + 41380 x1"); else LOG("GU recipe 3317: 41372 x2 + 41371 x1");
}
static bool cleared(int group) {
    u32 save=player();
    if(!split || !save || !global(0x188ad90)) return false;
    for(const u32 *p=tasks[group];*p;p++) if(call(0x523da4,save+1068,*p)==1) return true;
    return false;
}
CB(orders) {
    u32 o=arg(c,0),t=word(o+7960);
    if(!t || word(t+100)!=474) return;
    int n=half(o+98),native=0;
    if(n>474) return;
    while(native<n && half(o+204+native*6)<242) native++;
    if(native>242) return;
    if(alt.id) select_serpent(t);
    int seen[COUNT(tasks)]={0},count=0;
    u16 rows[COUNT(gates)*3];
    for(int i=0;i<COUNT(gates);i++) {
        int g=gates[i];
        if(!seen[g]) seen[g]=cleared(g)?1:-1;
        if(seen[g]>0) { rows[count++]=242+i; rows[count++]=0xff00; rows[count++]=0; }
    }
    if(count) write(o+204+native*6,rows,count*2);
    put16(o+98,native+count/3);
    report("GU jewels: native=% unlocked=%/%",native,count/3,COUNT(gates));
}
// -1: invalid/custom but locked, 0: vanilla order, 1: checked and payable.
static int order(u32 o,int cursor,Recipe *r) {
    int slot=byte(o+cursor);
    if(slot>=8) return -1;
    u32 row=o+10452+48*slot;
    int id=half(row+2),idx=half(row+4);
    if(!((id>=2991 && id<=3330) || (id>=10044 && id<=10150))) return 0;
    if(idx<242 || idx>=474 || half(row)) return -1;
    *r=(id==3317 && selected)?alt:recipes[idx-242];
    u8 raw[20]; read(row+16,raw,20);
    if(r->id!=id || r->idx!=idx || !same(raw,&r->price,20) || !cleared(gates[idx-242])) return -1;
    if(waived()) {
        if(!allow_free) return -1;
        __builtin_memset(r->mats,0,sizeof r->mats);
    }
    return 1;
}
static bool make(Recipe *r) {
    u32 p=player(),box=chest();
    if(!p || !box || !pouch() || word(p+36)<r->price || !call(0x199830,box,r->id)) return false;
    Bill bill[4]; int n=0;
    for(int i=0;i<4;i++) if(r->mats[i].id) {
        Bill b=stock(r->mats[i].id,r->mats[i].n);
        if(b.bag+b.box<b.n) return false;
        bill[n++]=b;
    }
    return pay(bill,n,r->id,2,r->price);
}
CB(confirm) {
    u32 o=arg(c,0); Recipe r;
    if(!byte(o+5) && (word(o+108)&0x6000)==0x2000 && order(o,8049,&r)<0) { call(0x54f260,0,3); skip(c,0); }
    else next(c);
}
CB(craft) {
    Recipe r; int status=order(arg(c,0),68,&r);
    if(!status) { next(c); return; }
    call(0x54f260,0,status>0 && make(&r)?10:3); skip(c,0);
}
