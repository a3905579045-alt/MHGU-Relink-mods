// Store 16-bit IDs outside GU's 12-bit native save. Two generations, each tied to a character CRC.
enum { pages=10000, bag_size=32, save_max=65536 };
typedef struct { u32 stacks[pages+bag_size]; Collection sigils; u32 stamp; } Snapshot;
typedef struct { u32 seq; int file; } Generation;
static Generation history[2];
static Snapshot loaded,staged,decoded;
static bool selecting,pending,changed[2];
static int slot=-1;
static u32 owners[2];
static u8 scratch[2097153],encoded[save_max];
static const char *failure;
#define REQUIRE(ok,reason) do { if(!(ok)) { failure=reason; return false; } } while(0)
static void warn_save(void) {
    slot=-1; selecting=pending=false; bind_box(0);
    char err[180]; fmt(err,"Frontier save: $",failure?failure:"storage error"); rm_log(2,err,length(err));
    const char *msg=find(err,"requires the legacy SDK")?"此存档需同时启用原来的旧 SDK 和旧模组。请退出，不要保存。":
        find(err,"missing legacy material")?"旧 SDK 没有恢复独立档里的工房素材，已停止转换。请退出，不要保存。":
        find(err,"ambiguous legacy overflow")?"独立快照与旧箱扩展数量无法安全合并，请还原混装前的整套备份。请退出，不要保存。":
        "扩展物品存档不匹配或读写失败，请检查备份。请退出，不要保存。";
    rm_notify(RM_STR("边境 SDK"),msg,length(msg)); failure=0;
}
static bool stamp(u32 buf,u32 k,u32 *hash) {
    REQUIRE(buf && k<3 && word(buf)==198 && byte(buf+4+k),"invalid GU character header");
    u32 a=word(buf+16+k*4),b=k==2?5159064:word(buf+20+k*4);
    REQUIRE(a>=28 && b<=5159064 && a<b && b-a>=1177000 && b-a<1179000,"unexpected GU save layout");
    inventory(buf+a,scratch,b-a,false); *hash=crc32(scratch,b-a); return true;
}
static int size_of(int k) { return k?bag_size:box_size; }
static int capacity(int k,bool shared) { return shared && !k?pages:size_of(k); }
static u32 *stacks(Snapshot *x,int k) { return x->stacks+(k?pages:0); }
static bool insert_stack(u32 *list,int k,int i,int id,int n,bool shared) {
    REQUIRE(i>=0 && i<capacity(k,shared) && !list[i] && n>0 && n<=(!k && shared?9999:99),"invalid stack in sidecar");
    REQUIRE(shared?owned(id):valid(id),"unregistered item"); list[i]=id|(n<<16); return true;
}
static bool consume(const char **p,const char *s) {
    int n=length(s); if(!same(*p,s,n)) return false;
    *p+=n; return true;
}
static int decimal(const char **p) {
    const char *start=*p; int n=0;
    while(**p>='0' && **p<='9') { n=n*10+*(*p)++-'0'; if(n>65535) return -1; }
    return *p==start?-1:n;
}
static bool import_json(int k) {
    char path[48],prefix[48]; int len=fmt(path,"save_0/mhgu-sdk-%.json",k);
    if(split || !rm_save_exists(path,len)) return true;
    int size=rm_save_read(path,len,scratch,sizeof scratch-1),n=0,skipped=0;
    REQUIRE(size>0 && size<(int)sizeof scratch,"cannot read SDK save");
    for(int i=0;i<size;i++) {
        u8 ch=scratch[i]; REQUIRE(ch,"invalid SDK save");
        if(ch!=' ' && (ch<9 || ch>13)) scratch[n++]=ch;
    }
    scratch[n]=0; char *json=(char*)scratch;
    int start=fmt(prefix,"{\"version\":2,\"slot\":%,\"data\":{",k);
    REQUIRE(n>=start+2 && same(json,prefix,start) && same(json+n-2,"}}",2),"unsupported SDK save");
    for(int j=0;j<2;j++) {
        const char *p=find(json,j?"\"custom_pouch\":" : "\"custom_items\":");
        if(!p) continue;
        REQUIRE(consume(&p,"["),"invalid SDK inventory");
        u16 seen[box_size]={0};
        while(*p!=']') {
            REQUIRE(consume(&p,"{\"slot\":"),"invalid SDK stack"); int idx=decimal(&p);
            REQUIRE(consume(&p,",\"item_id\":"),"invalid SDK stack"); int id=decimal(&p);
            REQUIRE(consume(&p,",\"count\":"),"invalid SDK stack"); int q=decimal(&p);
            REQUIRE(consume(&p,"}") && idx>=0 && idx<size_of(j) && id>=vanilla && id<65535 && q>0 && q<=99,"invalid SDK item");
            REQUIRE(!seen[idx],"duplicate SDK stack"); seen[idx]=id;
            if(!valid(id)) skipped++;
            else if(!insert_stack(stacks(&loaded,j),j,idx,id,q,false)) return false;
            if(*p!=']') REQUIRE(consume(&p,",") && *p!=']',"invalid SDK stack");
        }
    }
    report("Frontier: imported v2 items only, slot=% left in legacy JSON=%",k,skipped); return true;
}
static bool decode(const u8 *b,int size,int k,Generation *g) {
    int end=size-4,p=13;
    REQUIRE(size>=21 && size<=save_max && crc32(b,end)==get32(b+end),"corrupt RM snapshot");
    bool v4=same(b,"FM04",4) || same(b,"FS04",4),shared=same(b,"FM03",4) || same(b,"FM04",4);
    g->seq=get32(b+5);
    REQUIRE((v4 || shared || same(b,"FS02",4)) && b[4]==k && g->seq,"invalid RM snapshot");
    __builtin_memset(&decoded,0,sizeof decoded); decoded.stamp=get32(b+9);
    for(int j=0;j<2;j++) {
        REQUIRE(p+2<=end,"truncated RM inventory");
        int n=get16(b+p); p+=2;
        REQUIRE(n<=capacity(j,shared) && p+n*6<=end,"invalid RM inventory");
        for(int i=0;i<n;i++,p+=6) if(!insert_stack(stacks(&decoded,j),j,get16(b+p),get16(b+p+2),get16(b+p+4),shared)) return false;
    }
    if(v4) {
        REQUIRE(p<end,"missing sigils"); int n=b[p++];
        REQUIRE(n<=96 && p+9*n==end,"invalid sigil count");
        for(int i=0;i<n;i++,p+=9) REQUIRE(load_sigil(&decoded.sigils,b+p),"invalid sigil roll or binding");
    }
    REQUIRE(p==end,"unexpected snapshot data"); return true;
}
static bool separate(void) {
    REQUIRE(chest() && pouch(),"missing inventory");
    for(int j=0;j<2;j++) {
        u32 *list=stacks(&loaded,j);
        for(int i=0;i<size_of(j);i++) {
            u16 id=list[i]; if(!id || owned(id)) continue;
            u32 n=0;
            for(int l=i;l<size_of(j);l++) if((u16)list[l]==id) { n+=list[l]>>16; list[l]=0; }
            REQUIRE((j?call(0x19c21c,pouch(),id):call(0x199048,chest(),id))>=n,"missing legacy material during standalone migration");
        }
    }
    u32 buf[box_size]; inventory(chest()+26,buf,sizeof buf,false);
    for(int i=0;i<box_size;i++) REQUIRE(!owned((u16)buf[i]) || (buf[i]>>16)<=99,"ambiguous legacy overflow");
    return true;
}
static int filename(char *p,int k,int i) { return format(p,48,"save_0/frontier-rm-%-%.bin",k,i); }
static bool select_slot(int k,u32 hash,bool fresh) {
    REQUIRE(k>=0 && k<3 && rm_save_tx_status()==-1 && rm_save_tx_recover()==1,"snapshot recovery failed");
    __builtin_memset(history,0,sizeof history); __builtin_memset(&loaded,0,sizeof loaded);
    u32 best=0; bool shared=false;
    for(int i=0;i<3;i++) {
        char path[48]; int n=filename(path,k,i);
        if(!rm_save_exists(path,n)) continue;
        Generation g={.file=i};
        if(!decode(scratch,rm_save_read(path,n,scratch,save_max),k,&g)) return false;
        REQUIRE(!history[1].seq && history[0].seq!=g.seq,"incomplete snapshot rotation");
        if(g.seq>history[0].seq) { history[1]=history[0]; history[0]=g; } else history[1]=g;
        if(!fresh && decoded.stamp==hash && g.seq>best) { best=g.seq; loaded=decoded; shared=scratch[1]=='M'; }
    }
    if(!fresh && !history[0].seq) { if(!import_json(k)) return false; }
    else if(!fresh) {
        REQUIRE(best,"no matching RM snapshot"); REQUIRE(!shared || split,"split snapshot requires the legacy SDK");
        if(split && !shared && !separate()) return false;
    }
    slot=k; changed[0]=changed[1]=false;
    if(fresh) report("Frontier: slot=% snapshot=new",slot); else report("Frontier: slot=% snapshot=@",slot,hash);
    return true;
}
static void store32(u8 *b,u32 v) { __builtin_memcpy(b,&v,4); }
static void store16(u8 *b,u16 v) { __builtin_memcpy(b,&v,2); }
static bool commit(void) {
    int i=0; while((history[0].seq && history[0].file==i) || (history[1].seq && history[1].file==i)) i++;
    Generation g={history[0].seq+1,i};
    u8 *b=encoded; __builtin_memcpy(b,split?"FM04":"FS04",4); b[4]=slot;
    store32(b+5,g.seq); store32(b+9,staged.stamp); int pos=13;
    for(int k=0;k<2;k++) {
        u32 *list=stacks(&staged,k); int start=pos,n=0; pos+=2;
        for(int j=0;j<capacity(k,split);j++) if(list[j]) {
            store16(b+pos,j); store32(b+pos+2,list[j]); pos+=6; n++;
        }
        store16(b+start,n);
    }
    _Static_assert(22+6*(pages+bag_size)+96*9<=save_max,"snapshot capacity");
    b[pos++]=staged.sigils.n;
    for(int j=0;j<staged.sigils.n;j++) {
        Sigil v=staged.sigils.list[j]; store16(b+pos,v.plan->id); b[pos+2]=v.roll->skill;
        b[pos+3]=v.value; b[pos+4]=v.extra; store32(b+pos+5,v.key); pos+=9;
    }
    store32(b+pos,crc32(b,pos)); pos+=4;
    if(!decode(b,pos,slot,&g)) return false;
    char path[48],old[48]; int n=filename(path,slot,i),len=filename(old,slot,history[1].file);
    REQUIRE(rm_save_tx_begin()==1,"cannot start snapshot transaction");
    if(rm_save_tx_write(path,n,b,pos)!=1 || (history[1].seq && rm_save_tx_delete(old,len)!=1) || rm_save_tx_commit()!=1) {
        rm_save_tx_discard(); failure="snapshot transaction failed"; return false;
    }
    REQUIRE(rm_save_read(path,n,scratch,save_max)==pos && same(scratch,b,pos),"snapshot readback failed");
    history[1]=history[0]; history[0]=g; loaded=staged;
    report("Frontier: saved slot=% seq=@ stamp=@",slot,g.seq,staged.stamp); return true;
}
static bool put_extra(u32 owner,u32 *list) {
    for(int i=box_size;i<pages;i++) if(list[i]) {
        u32 id=(u16)list[i],n=list[i]>>16,before=call(0x199048,owner,id);
        REQUIRE(call(0x1990dc,owner,id,n,0)<=1 && call(0x199048,owner,id)==before+n,"cannot return virtual stack");
    }
    return true;
}
static bool take_extra(u32 owner,u32 *list) {
    int j=box_size;
    for(int i=0;i<item_count;i++) if(owned(ids[i])) {
        u32 id=ids[i],n=call(0x199048,owner,id); if(!n) continue;
        REQUIRE(n<=(pages-j)*9999u,"invalid virtual stock");
        call(0x1995b4,owner,id,n); u32 left=call(0x199048,owner,id);
        REQUIRE(left<=n,"invalid virtual debit"); n-=left;
        while(n) { int q=min(n,9999); list[j++]=id|(q<<16); n-=q; }
        REQUIRE(!left,"virtual stock frozen");
    }
    return true;
}
static bool restore(int k,u32 owner,bool adopt) {
    if(slot<0) return true;
    u32 *list=stacks(&loaded,k); int n=size_of(k);
    if(!split) { int i=0; while(i<n && !list[i]) i++; if(i==n) return true; }
    REQUIRE(owner,"missing inventory");
    u32 original[box_size],placed[box_size]={0}; inventory(owner+26,original,n*4,false);
    if(split) for(int i=0;i<n;i++) if(owned((u16)original[i])) {
        if(adopt) list[i]=original[i];
        original[i]=0;
    }
    if(adopt) return true;
    int j=0;
    for(int i=0;i<n;i++) if(list[i]) {
        int dst=i;
        if(original[i]) {
            while(j<n && (list[j] || original[j])) j++;
            REQUIRE(j<n,"no empty slot for SDK item"); dst=j++;
        }
        placed[dst]=list[i];
    }
    for(int i=0;i<n;i++) if(!original[i]) {
        put(owner+26+4*i,placed[i]);
        u16 id=placed[i]; if(!id) continue;
        if(split) call(0x1943d4,global(0x18583a8),id); else acquired[id]=1;
    }
    if(split && !k) return put_extra(owner,list);
    __builtin_memcpy(list,placed,n*4); return true;
}
static void load_store(int c,int k) {
    if(selecting) owners[k]=arg(c,0);
    else if(!restore(k,arg(c,0),false)) warn_save();
}
static void save_store(int c,int k) {
    if(split && slot<0) { next(c); return; }
    u32 owner=arg(c,0),*list=stacks(&staged,k),buf[box_size]; int n=size_of(k);
    inventory(owner+26,buf,n*4,false); __builtin_memset(list,0,capacity(k,split)*4);
    for(int i=0;i<n;i++) {
        u16 id=buf[i];
        if(split?owned(id):id>=vanilla) { list[i]=buf[i]; put(owner+26+4*i,0); }
    }
    // Restore masked slots even on a failed debit or native call. Never write a partial sidecar.
    bool virtual_box=split && !k,ok=!virtual_box || take_extra(owner,list);
    int rc=ok?rm_call_next(c):rm_call_skip(c,0);
    for(int i=0;i<n;i++) if(list[i]) put(owner+26+4*i,list[i]);
    if(virtual_box && !put_extra(owner,list)) ok=false;
    if(!ok || rc) warn_save(); else if(slot>=0) changed[k]=true;
}
CB(load_box) { load_store(c,0); }
CB(load_bag) { load_store(c,1); }
CB(save_box) { save_store(c,0); }
CB(save_bag) { save_store(c,1); }
static bool update_save(int c) {
    u32 p=arg(c,0),mode=word(p+56),step=word(p+60),hash=0;
    bool load=(mode==1 || mode==4 || mode==5) && step==14,fresh=!mode && step<=6;
    if(load || fresh) {
        bind_box(0); slot=-1; pending=false; selecting=true; owners[0]=owners[1]=0;
        if(load && !stamp(word(p+40),word(p+64),&hash)) { next(c); return false; }
    }
    REQUIRE(!rm_call_next(c),"native save step failed");
    u32 after=word(p+60);
    if(load || fresh) {
        selecting=false;
        if((load && after==17) || (fresh && step==6 && after==9 && byte(p+108)==1)) {
            if(!select_slot(word(p+64),hash,fresh)) return false;
            bool adopt=split && !fresh && !history[0].seq;
            for(int k=0;k<2;k++) if(!restore(k,owners[k],adopt)) return false;
            bind_box(&loaded.sigils);
        }
    } else if(slot>=0) {
        if(((((mode==2 || mode==6) && (step==18 || step==20)) || (mode==3 && step==19)) && after==21) ||
            (mode==8 && step==36 && after==37) || ((mode==10 || mode==11) && step==61 && after==62)) {
            u32 buf=word(p+40); REQUIRE(buf && byte(buf+7)==slot && bound,"wrong character");
            if(!stamp(buf,slot,&staged.stamp)) return false;
            staged.sigils=box;
            for(int k=0;k<2;k++) {
                if(!changed[k]) __builtin_memcpy(stacks(&staged,k),stacks(&loaded,k),capacity(k,split)*4);
                changed[k]=false;
            }
            pending=true;
        } else if(pending && (step==21 || step==37 || step==62) && after!=step) {
            pending=false;
            if(after==step+3 && (byte(p+108) || byte(p+112))) return commit();
        }
    }
    return true;
}
CB(save_state) { if(!update_save(c)) warn_save(); }
