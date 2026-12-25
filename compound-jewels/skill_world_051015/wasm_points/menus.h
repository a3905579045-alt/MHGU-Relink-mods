// Virtual rows use the native smithy and equipment menus. Dispatch purchases on the game thread.
typedef struct { u32 key; const Plan *plan; int index; bool free,erase; } Request;
typedef struct {
    u32 root,cur,key,panel;
    int pos,offset,shift,category,material,owned,need;
    bool shop,open,list;
    Request confirm;
} Menu;
static Menu menu;
static Request request;
static bool tracking_cursor;
static char notice[160];
static int choice,index_sigil;
static u32 copy,rows,materials;
static const int groups[]={-1,13,14,17,16,0,7,1,11,2,12,3,9,8,6,4,10};
static const char *const skills[]={0,"攻击","属性","异常值","会心","防御"};
#define CREST "<COL FFD760FF><ICON OT_FIGHT></COL> "
#define GAP "                                      "
#define MORE "                                   "
#define FLIP "    <ICON KEY_RL>翻页"
#define PROMPT "请选择想生产的纹章。"
static const char *icon(const Plan *r) {
    return r->kind>=0?"<COL F3A0FFFF><ICON OT_FIGHT></COL> ":r->item==344?"<COL 79E6FFFF><ICON OT_FIGHT></COL> ":CREST;
}
static const Plan *recipe(int k,int idx) {
    for(int i=0;i<COUNT(plans);i++) if(plans[i].kind==k && !idx--) return plans+i;
    return 0;
}
static int options(int k) {
    int n=0; for(int i=0;i<COUNT(plans);i++) n+=plans[i].kind==k; return n;
}
static const Plan *pick(void) { return recipe(groups[menu.category],choice); }
static void title(char *out,Sigil v,bool full) {
    const char *name=v.roll->title?v.roll->title:v.plan->skill;
    int n;
    if(full && v.plan->effect && v.roll->skill!=6) { format(out,120,"$",v.plan->effect); return; }
    if(name && v.roll->skill!=6) n=format(out,120,"$",name);
    else n=format(out,120,"$ +%",name?name:skills[v.roll->skill],v.value);
    if(v.extra) {
        if(full) format(out+n,120-n," / $强化 +%",weapons[v.plan->kind],v.extra);
        else format(out+n,120-n," (+%)",v.extra);
    }
}
static int random_between(int lo,int hi) {
    if(lo==hi) return lo;
    u32 v,n=hi-lo+1; do { v=call(0x27c8f8); } while(v>=65536-65536%n);
    return lo+v%n;
}
static const char *produce(const Plan *r,bool free) {
    if(box.n>=COUNT(box.list)) return "纹章箱已满";
    if(!player() || !pouch() || !chest()) return "道具箱未准备好";
    if(word(player()+36)<(u32)r->cost) return "资金不足";
    if(waived()!=free) return "免素材状态已变化，请重试";
    Bill bill={0};
    if(free) { if(!allow_free) return "请先关闭免素材"; }
    else { bill=stock(r->item,r->n); if(bill.bag+bill.box<r->n) return "素材不足"; }
    int roll=random_between(1,100),cost=r->cost;
    if(r->others[0] && roll>50) r=plan_for(r->others[roll>75]);
    CHECK(r);
    for(int i=0;i<COUNT(r->roll);i++) {
        const Roll *a=r->roll+i; if(roll>a->chance) continue;
        Sigil v={r,a,0,random_between(a->low,a->high),random_between(r->low,r->high)};
        if(!pay(&bill,!free,0,0,cost)) return "扣款失败，制作取消";
        index_sigil=box.n; box.list[box.n++]=v;
        char text[120]; title(text,v,!r->skill); fmt(notice,"制作成功：$",text); return 0;
    }
    return "纹章配方无效";
}
static const char *change(Request req,u32 key,bool *changed) {
    if(!key || key!=req.key) return "武器已切换，请重试";
    if(req.plan) return produce(req.plan,req.free);
    if(req.index<0 || req.index>=box.n) return "请选择纹章";
    Sigil *v=box.list+req.index;
    if(req.erase) {
        if(v->key) return "请先回收";
        box.n--; __builtin_memmove(v,v+1,(box.n-req.index)*sizeof *v); index_sigil=max(0,min(req.index,box.n-1)); return "已丢弃";
    }
    if(!v->key) {
        if(!fits(*v,key)) return "武器类型不符";
        if(has_plan(key,v->plan,box.n)) return "同种纹章不可重复装备";
        if(bonuses(key).n>=3) return "当前武器已满";
        v->key=key;
    } else v->key=0;
    *changed=true; return v->key?"装备成功":"已回收";
}
static void unbind(void) {
    clear_wave(&line); clear_wave(&ring); wave_key=0; bind_moves(0,(Bonus){0}); last.key=0;
}
static void bind_box(const Collection *b) {
    unbind(); bound=b!=0; box.n=0; if(b) box=*b;
    // Only normalize the selected generation, in slot order. Persist on the next normal save.
    int recovered=0;
    for(int i=0;i<box.n;i++) {
        Sigil *v=box.list+i;
        if(v->key && has_plan(v->key,v->plan,i)) { v->key=0; recovered++; }
    }
    if(recovered) {
        report("Sigil: recovered duplicates=%",recovered);
        rm_notify(RM_STR("纹章装备"),RM_STR("同种纹章保留第一枚，其余已回收到纹章箱。"));
    }
    request=(Request){0}; menu=(Menu){0}; choice=index_sigil=0; notice[0]=0;
}
static void sigil_frame(void) {
    if(!bound) return;
    Hunter h=hunter(); u32 mode=h.e?word(global(0x188ca48)+28):0;
    u32 carrier=h.e?stock_weapon(h.e):0,key=mode==2 || (mode==5 && box.n)?sample(carrier):0;
    bool changed=false;
    if(request.key) {
        Request req=request; request=(Request){0};
        const char *msg=change(req,mode==2?key:0,&changed); if(msg) fmt(notice,"$",msg);
        report("Sigil: $",notice);
    }
    if(!key) { if(last.key) unbind(); return; }
    if(!changed && last.a==h.actor && last.e==h.e && last.mode==mode && last.key==key && last.carrier==carrier) {
        if(last.watch) {
            bool b=alive(h.actor,0x1750450) && triple(h.actor);
            if(b!=last.boost) { last.boost=b; call(0x26fc24,h.e); }
        }
        return;
    }
    Bonus t=bonuses(key);
    unbind(); last.a=h.actor; last.e=h.e; last.mode=mode; last.key=key; last.carrier=carrier;
    if(mode==5 && t.wave) wave_key=key;
    if(mode==5 && t.moves) bind_moves(key,t);
    last.watch=t.fx[8]>0; last.boost=last.watch && alive(h.actor,0x1750450) && triple(h.actor);
    if(changed || t.n) {
        call(0x26fc24,h.e); report("Sigil: scene=% weapon=% equipped=% attack=%",mode,key,t.n,i16(h.e+830));
    }
}
static u32 text(int i,const char *str,...) {
    CHECK(i>=0 && i<16);
    char buf[384]; va_list ap; va_start(ap,str); int n=render(buf,sizeof buf,str,ap); va_end(ap);
    u32 p=copy+96+i*384; write(p,buf,n+1); return p;
}
static void help(u32 str) {
    u32 ui=global(0x1899458),h=ui?call(0x55d2b4,ui,0):0;
    if(!h || !word(h+52)) return;
    u32 w=call(0x65cb3c,h,4); if(!w || word(w)!=base+0x1777bc0 || !word(w+36)) return;
    call(0x56e808,w,9,1,str); put8(w+84,255);
    if(!menu.shop) put8(menu.root+864,1);
}
typedef struct { int start,row,count,n; } Page;
static Page page(void) {
    Menu *m=&menu;
    int n=m->shop?(m->list?options(groups[m->category]):COUNT(groups)):max(1,box.n);
    int idx=m->shop?choice:index_sigil,start=idx/6*6;
    return (Page){start,idx-start,min(6,n-start),n};
}
static Page visible(void) {
    return menu.open?page():(Page){0,menu.pos-menu.offset,menu.shop?5:6,0};
}
static Page cursor(void) {
    Page b=visible(); u8 buf[36]; read(menu.cur,buf,36); write(copy,buf,36);
    call(0x54edec,copy,b.count,1,0); put8(copy+13,b.row); return b;
}
CB(cursor_move) {
    Menu *m=&menu;
    if(!tracking_cursor || arg(c,0)!=m->cur) { next(c); return; }
    Page b=cursor(); u32 dirs=arg(c,1); set_arg(c,0,copy); next(c);
    int row=byte(copy+13); if(row>=b.count) return;
    if(m->open) {
        int pick=b.start+row;
        if((dirs&0xa0) && b.n>6) {
            int pages=(b.n+5)/6;
            pick=min(b.n-1,((b.start/6+pages+((dirs&0x20)?1:-1))%pages)*6+row);
        }
        if(pick!=b.start+b.row) { m->confirm.key=0; notice[0]=0; }
        if(m->shop) choice=pick; else index_sigil=pick;
        return;
    }
    if(!m->shop && (dirs&0x50) && ((b.row==5 && !row) || (!b.row && row==5))) {
        m->offset=1-m->offset; row=m->offset?5:0;
    }
    m->pos=m->offset+row; put8(m->cur+13,m->shop?min(m->pos,3):m->pos-(m->pos>3));
}
static bool smith(u32 r) { return byte(r+4)==1 && byte(r+8050)==4 && half(r+11540)==7 && !half(r+11542); }
static bool gear(u32 r) { return !word(r+60) && word(r+64)==3 && word(r+88)==1 && word(r+116)==5 && byte(r+350)==6 && word(r+132)<6; }
static void hide(void) {
    if(menu.panel && word(menu.root+52) && call(0x65cb3c,menu.root,10)==menu.panel) call(0x65cbc4,menu.root,10);
    menu.panel=0; menu.material=0;
}
CB(draw_material) {
    u32 p=arg(c,0),r=menu.root;
    if(!r || p!=menu.panel || word(p+76)!=r+11808 || !smith(r)) { next(c); return; }
    put(p+76,materials); int rc=rm_call_next(c); put(p+76,r+11808); CHECK(!rc);
}
static void material(const Plan *r,int owned,int need) {
    Menu *m=&menu; u32 p=call(0x65cb3c,m->root,10);
    if(!p || word(p)!=base+0x176e640 || word(p+76)!=m->root+11808) { hide(); return; }
    if(m->panel==p && m->material==r->item && m->owned==owned && m->need==need) return;
    u32 items=global(0x18583a8),strings=global(0x18583ac);
    if(!items || !strings) { hide(); return; }
    u32 item=call(0x194228,items,r->item),name=call(0xb84114,strings,2*r->item);
    if(!item || word(item+8)!=(u32)r->item || !name) { hide(); return; }
    u32 color=call(0x560d3c,global(0x1899458),byte(item+25),1);
    u32 mat[21]={0,color,byte(item+24)|(1<<16),need|((u32)min(65535,owned)<<16),0,name}; write(materials,mat,sizeof mat);
    m->material=r->item; m->owned=owned; m->need=need;
    if(m->panel!=p) { m->panel=p; call(0x65cba0,m->root,10); }
    put8(p+80,byte(p+80)|1);
}
static int shift(void) {
    u32 gfx=global(0x2126998); if(!gfx || word(gfx)!=base+0x1754a58) return 0;
    u32 w=word(gfx+0x44bac0),h=word(gfx+0x44bac4),ui=word(gfx+0x44bac8);
    if(!h || w>16384 || ui<1280 || ui>=w*720/h) return 0;
    int margin=w*720/h-ui; return margin>=240?-41:margin/10;
}
static bool input(u32 down) {
    Menu *m=&menu; bool back=down&0x4000,ok=down&0x2000;
    if(!m->open) {
        if(back) return ok;
        if(!ok || m->pos!=(m->shop?4:3)) return false;
        if(m->shop) { m->shift=shift(); choice=0; LOG("Sigil: smithy"); } else LOG("Sigil: equipment");
        m->open=true; notice[0]=0; call(0x54f260,0,6);
    } else if(back) {
        if(m->confirm.key) m->confirm.key=0;
        else if(m->list) { hide(); choice=m->category; m->list=false; }
        else m->open=false;
        notice[0]=0; call(0x54f260,0,2);
    } else if(request.key) return true;
    else if(ok) {
        if(m->confirm.key) { request=m->confirm; m->confirm.key=0; }
        else if(m->list) m->confirm=(Request){.key=m->key,.plan=pick(),.free=waived()};
        else if(m->shop) { m->category=choice; m->list=true; choice=0; }
        else if(index_sigil<box.n) request=(Request){.key=m->key,.index=index_sigil};
        else return true;
        notice[0]=0; call(0x54f260,0,6);
    } else if(!m->shop && (down&0x8000)) {
        if(index_sigil<box.n && !box.list[index_sigil].key) {
            m->confirm=(Request){.key=m->key,.index=index_sigil,.erase=true}; notice[0]=0;
        }
    } else return false;
    return true;
}
static void controller(int c,bool shop) {
    Menu *m=&menu; u32 root=arg(c,0);
    if(!(shop?smith(root):gear(root))) {
        if(m->root==root) { hide(); m->root=0; }
        next(c); return;
    }
    if(!shop && m->root==root) put8(root+349,word(root+132));
    u32 pad=global(0x188c670),scene=global(0x188ca48),key=bound && scene && word(scene+28)==2?weapon(hunter()):0;
    if(!key || !pad || (m->root && m->key!=key)) {
        bool swallow=m->root && (m->open || m->pos==(shop?4:3));
        if(m->root==root) hide();
        m->root=0; if(swallow) skip(c,0); else next(c); return;
    }
    if(m->root!=root || m->shop!=shop) {
        u32 cur=root+(shop?8036:336); int pos=byte(cur+13);
        if(!shop && pos>=3) pos++;
        *m=(Menu){.root=root,.cur=cur,.shop=shop,.key=key,.pos=pos,.offset=pos==6};
    }
    if(call(0x65d9e8)) { next(c); return; }
    if(input(word(pad+27644))) skip(c,0);
    else { tracking_cursor=true; int rc=rm_call_next(c); tracking_cursor=false; CHECK(!rc); }
    if(!shop && gear(root)) put8(root+349,visible().row);
}
CB(smith_ctrl) { controller(c,true); }
CB(gear_ctrl) { controller(c,false); }
static void draw_recipes(void) {
    Menu *m=&menu; Page b=page();
    for(int i=0;i<b.count;i++) {
        int idx=b.start+i,k=groups[m->list?m->category:idx];
        const Plan *r=recipe(k,m->list?idx:0); CHECK(r);
        const char *name=k<0?"通用":weapons[k]; char tmp[80];
        if(m->list) {
            name=r->skill?r->skill:r->name;
            const char *suffix=find(name," / ");
            if(suffix) { fmt(tmp,"$$",suffix,m->shift<0?"":"纹章"); name=tmp; }
            else if(m->shift<0 && find(name,"稀有度 ")) { fmt(tmp,"稀有$",find(name,"稀有度 ")); name=tmp; }
            else if(m->shift<0 && find(name,"至天 ")) { fmt(tmp,"至天$",find(name,"至天 ")); name=tmp; }
        }
        if(m->confirm.key && idx==choice) name=m->shift<0?"确认？":"确认制作";
        int dx=m->shift+(idx==choice?10:0); char pad[48]={0}; __builtin_memset(pad,' ',max(dx,-dx));
        put(rows+4+i*8,1); put(rows+8+i*8,text(i+1,"$$$$",dx>0?pad:"",icon(r),name,dx<0?pad:""));
    }
    char pages[64]={0}; if(b.n>6) fmt(pages,FLIP "  %/%",b.start/6+1,(b.n+5)/6);
    if(!m->list) {
        int k=groups[choice]; const char *hint=k==17?"   技强化可用于双刀架势":k==16?"   需对应的边境武器":"";
        help(text(15,GAP PROMPT "\r\n$$    % 项配方$\r\n<ICON PAD_A>进入" MORE "<ICON PAD_B>返回$",
            icon(recipe(k,0)),k<0?"通用":weapons[k],options(k),hint,pages)); return;
    }
    const Plan *r=pick(); bool free=waived(),yes=m->confirm.key; int need=free && allow_free?0:r->n;
    char mat[88]="道具箱未准备好",status[160]; const char *note="";
    if(pouch() && chest()) {
        int n=have(r->item); material(r,n,need);
        if(m->panel && n<=99) mat[0]=0;
        else fmt(mat,"$  持有 % / 所需 %",r->item==343?"金刚原珠":"明王原珠",n,need);
        if(free) note=allow_free?"  免素材":"  请关闭免素材";
    } else hide();
    if(yes) fmt(status,"确认制作 $？",r->name);
    const char *hint=r->id==322?"  仅技强化可用于双刀":r->others[0]?"   同名50%  另两种各25%":"";
    help(text(15,GAP "$\r\n$% z    纹章箱 %/96   $$\r\n<ICON PAD_A>$" MORE "<ICON PAD_B>$$$",
         notice[0]?notice:yes?status:PROMPT,icon(r),r->cost,box.n,mat,note,yes?"确认":"制作",yes?"取消":"返回",hint,pages));
}
CB(draw_smith) {
    u32 p=arg(c,0),r=menu.root;
    if(!r || !menu.shop || word(p+76)!=menu.cur || word(p+84)!=r+11540 || !smith(r)) { next(c); return; }
    cursor(); u8 orig[60]; read(r+11540,orig,60); write(rows,orig,60);
    if(menu.open) draw_recipes();
    else {
        put(rows+36,1); put(rows+40,text(1,CREST "纹章制作"));
        if(menu.pos==4) help(text(15,"\r\n" CREST "制作后存入纹章箱，请到道具箱装卸。"));
    }
    u32 cur=menu.cur; put(p+76,copy); put(p+84,rows); int rc=rm_call_next(c);
    put(p+76,cur); put(p+84,r+11540); CHECK(!rc);
}
static void cell(u32 p,int id,u32 str,bool on,bool enabled) {
    call(0x56ea08,p,id,1,str); call(0x56e6fc,p,id,1,call(0x550354,enabled,on,0,0));
}
static const int sub[]={18,19,20,21,29,30};
static void equipment(u32 p) {
    Page b=page(); u32 key=menu.key; Bonus t=bonuses(key);
    static const int main_ids[]={3,4,5,6,9,10,11,13};
    u32 lines[8]={text(0,"         " CREST "纹章装备"),text(1,"         $ #%    % / 3",weapons[wkind(key)],(u16)key,t.n)};
    char desc[120]; int n=2;
    for(int i=0;i<box.n;i++) if(box.list[i].key==key) {
        Sigil v=box.list[i]; title(desc,v,false); CHECK(n<5); lines[n]=text(n,"$$",icon(v.plan),desc); n++;
    }
    for(;n<5;n++) lines[n]=text(n,"－ 空位 －");
    lines[5]=text(5,"攻击 +%    会心 +%$",t.fx[1],t.fx[4],"%");
    lines[6]=text(6,t.fx[3]?"属性 +%    防御 +%    异常 +%":"属性 +%    防御 +%",t.fx[2],t.fx[5],t.fx[3]);
    lines[7]=text(7,"纹章箱 %/96   %/%",box.n,b.start/6+1,(b.n+5)/6);
    for(int i=0;i<8;i++) cell(p,main_ids[i],lines[i],false,true);
    if(word(p+92)>8) cell(p,31,text(8,""),false,true);
    for(int i=0;i<6;i++) {
        u32 name;
        if(b.start+i<box.n) {
            Sigil v=box.list[b.start+i]; title(desc,v,false);
            name=text(9+i,"$$$",icon(v.plan),menu.confirm.key && i==b.row?"确认丢弃？":desc,v.key?" <ICON Check>":"");
        } else name=text(9+i,i?"":"暂无纹章");
        cell(p,sub[i],name,i==b.row,i<b.count);
    }
    if(index_sigil>=box.n) { help(text(15,"\r\n" CREST "尚无纹章，请先到加工店制作。\r\n<ICON PAD_B>返回")); return; }
    Sigil v=box.list[index_sigil]; char status[120];
    if(v.key) fmt(status,"$   已装备 $ #%",v.plan->name,weapons[wkind(v.key)],(u16)v.key);
    else fmt(status,"$   $",v.plan->name,has_plan(key,v.plan,box.n)?"同种已装备":"未装备");
    const char *action=v.key?"回收" MORE "<ICON PAD_B>返回":"装备" MORE "<ICON PAD_B>返回    <ICON PAD_Y>丢弃";
    if(v.roll->skill==94 && !v.key && wkind(key)==11) action="装备穿龙棍架势  <ICON PAD_B>返回  <ICON PAD_Y>丢弃";
    if(menu.confirm.key) action="确认" MORE "<ICON PAD_B>取消    丢弃后不可撤销";
    title(desc,v,true);
    help(text(15,GAP "$$\r\n$$\r\n<ICON PAD_A>$",icon(v.plan),notice[0]?notice:status,desc,box.n>6?FLIP:"",action));
}
CB(draw_gear) {
    u32 p=arg(c,0),r=menu.root;
    if(!r || menu.shop || word(p+152)!=0 || word(p+84)!=r+300 || word(p+156)!=3 || !word(p+36) || !word(p+180) || !gear(r)) return;
    if(menu.open) { equipment(p); return; }
    int row=menu.pos-menu.offset; static const int msgs[]={17,18,19,222,20,21};
    for(int i=0;i<6;i++) {
        int pos=i+menu.offset,j=pos-(pos>3);
        if(pos==3) cell(p,sub[i],text(0,CREST "纹章装备"),row==i,true);
        else cell(p,sub[i],call(0x55bac0,global(0x1899220),1,22,msgs[j]),row==i,byte(p+173+j)!=0);
    }
    if(menu.pos==3) help(text(15,"\r\n" CREST "同型号武器共享 3 孔，限每种 1 枚。"));
}
