import tkinter as tk
from tkinter import filedialog as files, messagebox as msg, ttk
import threading,queue,sys,os,sqlite3,tempfile
from pathlib import Path
import engine as e
nav='#1A2E78';tile='#30488A';ink='#172343';dim='#506071';sea='#456014';bg='#F6F8F4';white='#FFFFFF';mint='#DDEBC0';gold='#FFDB58'
r=tk.Tk()
r.title('Reference Builder   /   Desktop 1.6.9')
r.geometry('%dx%d'%(min(1130,r.winfo_screenwidth()-50),min(735,r.winfo_screenheight()-90)))
r.minsize(810,535)
r.configure(bg=bg)
def font(size,strong=False):
    return ('Yu Gothic UI' if os.name=='nt' else 'Noto Sans CJK JP',-size,'bold' if strong else 'normal')
def box(parent,color=None,**kw):
    return tk.Frame(parent,bg=color or parent['bg'],**kw)
def label(parent,text,size=14,color=ink,strong=False,**kw):
    return tk.Label(parent,text=text,font=font(size,strong),fg=color,bg=parent['bg'],anchor='w',justify='left',**kw)
olive='#6B8E23'
def btn(parent,title,command,color=sea,fg=white):
    b=tk.Button(parent,text=title,command=command,font=font(14,True),bg=color,fg=fg,activebackground='#122359',activeforeground=white,disabledforeground='#556279',cursor='hand2',relief='flat',bd=0,highlightthickness=0,pady=9,padx=14)
    def paint(hover=False):
        hot='#FFE88E' if color==gold else '#3C5697'
        b.configure(bg='#E0E5EA' if str(b['state'])=='disabled' else hot if hover else color)
    b.paint=paint
    b.bind('<Enter>',lambda _:paint(True))
    b.bind('<Leave>',lambda _:paint())
    return b
def heading(parent,t):
    label(parent,t,13,mint,True).pack(fill='x',pady=(16,5))
import links,viewer
doc=path=prior=blob=original=pending=None
rows=[];metrics=[];q=queue.Queue();count=0;busy=False;dirty=False
def discard():
    return not busy and (not dirty or msg.askyesno('保存前の結果','現在の未保存の結果を破棄しますか？'))
def controls():
    for b in (new,opendb,email):b.config(state='disabled' if busy else 'normal')
    revise.config(state='disabled' if busy else 'normal',text='改訂 Word を選択' if blob else '改訂 Word を選択（DBから）')
    if prior is not None:
        saveas.pack(side='right',padx=(7,0),before=save)
    else:
        saveas.pack_forget()
    saveas.config(state='normal' if blob and not pending and not busy else 'disabled')
    viewbutton.config(state='normal' if blob and not pending and not busy else 'disabled')
    save.config(state='normal' if dirty and not busy and not pending else 'disabled',text='上書き保存' if prior else 'SQLite を保存')
    failed=sum(row[1]=='要再取得' for row in rows) if blob and not pending else 0
    start.config(state='normal' if (pending or failed) and not busy else 'disabled',
                 text=f'失敗分を再取得（{failed}件）' if failed else '文献を取得    →')
    for button in (new,opendb,revise,saveas,save,viewbutton,start):button.paint()
    active=pending[0] if pending else path
    source.config(text=('DB   '+prior.name if prior else ('新規作成' if active else '改訂時は DB → Word の順で選択'))+('\nWord   '+active.name if active else ''))
def failure(kind,err,tb):
    import traceback
    msg.showerror('Reference Builder 1.6.9', ''.join(traceback.format_exception(kind,err,tb))[-1100:],parent=r)
r.report_callback_exception=failure
def revise_word(event=None):
    if busy:return
    if blob is None:
        status['text']='まず更新するSQLiteを選択してください'
        if not load():return
    r.after_idle(lambda:choose(True))
def load():
    global original,blob,prior,doc,path,rows,count,dirty,pending
    name=files.askopenfilename(parent=r,title='更新・閲覧する Reference Builder のDBを選択',filetypes=[('SQLite',('*.sqlite3','*.sqlite','*.db')),('All files','*.*')])
    if not name or not discard():return
    try:
        data=Path(name).read_bytes()
        items,num=links.verify(data)
    except Exception as ex:msg.showerror('DBを開けません',str(ex));return
    pending=None;rows,count=items,num;original=blob=data;prior=Path(name).resolve();doc=path=None;dirty=False
    refresh();controls();bar['value']=0;status['text']='閲覧中　改訂稿がある場合は「改訂Wordを選択」へ'
    return True
def choose(update):
    global original,prior,blob,path,doc,count,rows,dirty,pending
    if busy:return
    if update and not blob:return
    r.lift()
    status['text']='改訂した .docx を選択してください' if update else 'Word原稿を選択してください'
    r.update_idletasks()
    opt={'initialdir':str((path or prior).parent)} if update else {}
    name=files.askopenfilename(parent=r,title='改訂したWordを選択' if update else '新しい原稿を選択',filetypes=[('Word','*.docx'),('All files','*.*')],**opt)
    if not name:
        status['text']='Wordの選択をキャンセルしました。DBは変更されていません。'
        return
    if not update and not discard():return
    try:
        data=Path(name).read_bytes()
        hits=e.extract(data)
    except Exception as ex:msg.showerror('Wordを開けません',str(ex));return
    if not update:
        prior=original=blob=path=doc=None
        dirty=False
    pending=(Path(name),data)
    count=len({(x[0],x[1]) for x in hits})
    unique={}
    for i,(_,_,t,k) in enumerate(hits):
        unique.setdefault(k if t.strip() else i,(len(unique)+1,{'manual':'手入力','pmid':'PMID','doi':'DOI'}[k[0]],t,''))
    rows=list(unique.values());bar['value']=0;refresh();controls()
    status['text']='改訂稿を読み込みました → 左下の「文献を取得」を押してください' if update else 'プレビュー　「文献を取得」で書誌を取得します'
def work(skip_email=False):
    global busy
    if busy or not (pending or blob):return
    mail=email.get().strip()
    busy=True;controls();bar['value']=0;status['text']='照合中…'
    def job():
        try:
            with tempfile.TemporaryDirectory() as folder:
                src=None
                if blob:
                    src=Path(folder).resolve()/'prior.sqlite3';src.write_bytes(blob)
                q.put(('finish',e.build(pending[1] if pending else None,src,mail,lambda i,n:q.put(('progress',(i,n))),check_email=not skip_email)))
        except e.MailRequired as ex:q.put(('mail',ex.args[0]))
        except Exception as ex:q.put(('error',str(ex)))
    threading.Thread(target=job,daemon=True).start();r.after(100,poll)
def poll():
    global busy,blob,rows,count,dirty,pending,path,doc
    while not q.empty():
        kind,val=q.get()
        if kind=='progress':
            i,n=val;bar['value']=100*(i-1)/n;status['text']=f'文献を照合中　{i} / {n}';continue
        busy=False
        if kind=='mail':
            controls()
            status['text']='NCBI 連絡先を確認してください'
            reason='メールアドレスが未入力です。' if not email.get().strip() else 'メールアドレスの形式を確認してください。'
            text=(reason+'\n\n'+f'新規PMID {val} 件は取得できず、「要再取得」になります。\n'
                  '取得済み文献の再利用とDOIの照会は可能です。\n\n'
                  'メールを入力せずに続けますか？\n'
                  '「いいえ」で入力欄に戻ります。')
            if not pending:
                msg.showwarning('再取得前の確認',reason+'\nNCBI連絡先を入力して、もう一度「失敗分を再取得」を押してください。',parent=r)
                email.focus_set()
                return
            if msg.askyesno('PubMed 取得前の確認',text,icon='warning',default='no',parent=r):
                work(skip_email=True)
            else:
                email.focus_set();email.selection_range(0,'end')
                status['text']='メールを入力して、もう一度「文献を取得」を押してください'
            return
        if kind=='error':
            controls();msg.showerror('エラー',val);return
        old=blob
        if pending:path,doc=pending
        pending=None
        blob,rows,_,count=val;dirty=True;refresh();controls();bar['value']=100
        a,b=links.diff(old,blob)
        status['text']=f'未保存　追加 {len(a)} 件　除外 {len(b)} 件　再利用 {sum(x[1]=="再利用" for x in rows)} 件'
        title='内部DBを更新しました' if old else '内部DBを作成しました'
        total=lambda tag:sum(x[1]==tag for x in rows)
        text=(f'{(path or prior).name}\n引用 {count} か所　文献 {len(rows)} 件\n'
              f'新規取得 {total("取得")} 件　再利用 {total("再利用")} 件\n'
              f'手入力 {total("手入力")} 件　要再取得 {total("要再取得")} 件')
        if old:text+=f'\n追加 {len(a)} 件　除外 {len(b)} 件'
        if total('要再取得'):text+='\n連絡先・通信状況を確認し、左下の「失敗分を再取得」を押してください。'
        text+='\n\nファイルにはまだ保存していません。\nCtrl+S で保存、Ctrl+R で続けて改訂できます。'
        (msg.showwarning if total('要再取得') else msg.showinfo)(title,text,parent=r)
        return
    r.after(100,poll)
def view():
    try:viewer.show(blob,(path or prior).name)
    except Exception as ex:msg.showerror('一覧',str(ex))
def save_db(as_copy=False):
    global prior,original,dirty,doc,path
    if prior is None:as_copy=False
    if busy or not blob or pending or (not dirty and not as_copy):return
    try:
        if path and path.read_bytes()!=doc:raise ValueError('Wordが更新されています。再度選択してください。')
        out=None if as_copy else prior
        if not out:
            name=files.asksaveasfilename(parent=r,initialdir=str((path or prior).parent),initialfile=(path or prior).stem+('-copy.sqlite3' if as_copy else '-references.sqlite3'),defaultextension='.sqlite3',filetypes=[('SQLite','*.sqlite3')])
            if not name:return
            out=Path(name).resolve()
            if out.exists():
                msg.showwarning('別のファイル名を指定してください','既存ファイルは変更しません。新しい名前を指定してください。',parent=r)
                return
        a,b=links.diff(original,blob)
        errors=sum(x[1]=='要再取得' for x in rows)
        if (prior and not as_copy) or errors:
            text=f'{out.name}\n原稿　{(path or prior).name}\n追加 {len(a)} 件　除外 {len(b)} 件　要再取得 {errors} 件\n'
            if b:text+='\n除外予定（先頭5件）\n'+'\n'.join('・'+x[:48] for x in b[:5])+'\n'
            if prior and not as_copy:text+='\n更新前のDBは同じ場所の ReferenceBuilder-Backups に保存します。'
            if not msg.askyesno('保存の確認',text+'\n保存しますか？'):return
        backup=links.store(out,blob,None if as_copy else original)
        prior=out;original=blob;dirty=False;doc=path=None
        controls();status['text']=('保存先を切り替えました　' if as_copy else '保存しました　')+out.name+('　旧版をバックアップ済み' if backup else '')
    except Exception as ex:msg.showerror('保存できません',str(ex))
def refresh():
    for m,n in zip(metrics,[count,len(rows),sum(a[1]=='手入力' for a in rows),sum(a[1]=='要再取得' for a in rows)]):m['text']=str(n)
    tree.delete(*tree.get_children())
    for i,(n,kind,t,title) in enumerate(rows):
        tree.insert('','end',iid=str(i),values=(f'{n:02}',kind,(t or '（空欄）')+('   ·   '+title if title else '')),tags=(kind,))
    if rows:empty.place_forget()
    detail['text']='行を選択すると詳細が表示されます'
def selected(_):
    if tree.selection():
        n,k,t,s=rows[int(tree.selection()[0])]
        detail['text']=f'{n:02}    {k}    [[{t}]]\n{s}'
side=box(r,nav,width=274);side.pack(side='left',fill='y');side.pack_propagate(False)
rail=box(side);rail.pack(fill='both',expand=True,padx=21,pady=19)
brand=tk.Canvas(rail,height=26,bg=nav,highlightthickness=0,bd=0)
brand.pack(fill='x')
brand.create_polygon(0,0,26,0,0,26,fill=olive,outline='')
brand.create_polygon(15,26,26,15,26,26,fill=gold,outline="")
brand.create_text(34,13,text='R  /  B     D E S K T O P',fill=white,font=font(12,True),anchor='w')
label(rail,'Reference Builder',24,white,True).pack(fill='x',pady=(3,8))
heading(rail,'はじめる')
new=btn(rail,'Word から新規作成',lambda:choose(False),gold,ink);new.pack(fill='x')
opendb=btn(rail,'DB を開く',load,tile);opendb.pack(fill='x',pady=6)
source=label(rail,'',12,white,wraplength=215,height=3);source.pack(fill='x')
revise=btn(rail,'改訂 Word を選択',revise_word,tile);revise.pack(fill='x')
heading(rail,'NCBI 連絡先   ·   PMID 用')
email=tk.Entry(rail,font=font(14),bg=white,fg=ink,relief='flat');email.pack(fill='x',ipady=7)
label(rail,'PMIDとメールはNCBIへ、DOIは\nCrossref・DataCiteへ照会します。\n原稿本文はPC内で処理します。',12,'#FFFFFF').pack(fill='x',pady=12)
start=btn(rail,'文献を取得    →',work,gold,ink);start.pack(side='bottom',fill='x');start['state']='disabled'
main=box(r);main.pack(fill='both',expand=True,padx=22,pady=20)
top=box(main);top.pack(fill='x')
saveas=btn(top,'別名で保存',lambda:save_db(True),tile)
save=btn(top,'SQLite を保存',save_db,gold,ink);save.pack(side='right');save['state']='disabled'
viewbutton=btn(top,'文献一覧を見る',view,nav,white);viewbutton.pack(side='right',padx=7)
label(top,'引用文献',25,ink,True).pack(side='left')
cards=box(main);cards.pack(fill='x',pady=14)
for j,(title,color) in enumerate([('引用箇所',ink),('文献候補',sea),('手入力','#815506'),('要再取得','#B83D45')]):
    cards.columnconfigure(j,weight=1,uniform='m')
    c=box(cards,'#FFF9DF' if j==2 else white);c.grid(column=j,row=0,sticky='ew',padx=(0,7 if j<3 else 0))
    tk.Frame(c,height=3,bg=(nav,olive,gold,"#A7B49A")[j]).pack(fill="x")
    label(c,title,13,dim,True).pack(fill='x',padx=13,pady=(7,0))
    m=label(c,'0',25,color,True);m.pack(fill='x',padx=13,pady=(0,5));metrics.append(m)
style=ttk.Style();style.theme_use('clam')
style.configure('Treeview',rowheight=38,background=white,foreground=ink,font=font(14),borderwidth=0)
style.configure('Treeview.Heading',background='#E7EEDC',foreground=ink,font=font(13,True),relief='flat',padding=6)
style.map('Treeview',background=[('selected','#FFF0AE')],foreground=[('selected',ink)])
style.configure('Horizontal.TProgressbar',background=olive,troughcolor='#E4EAD9',borderwidth=0)
status=label(main,'Word から新規作成、または保存済みのDBを開いてください',13,dim);status.pack(side='bottom',fill='x',pady=(6,0))
bar=ttk.Progressbar(main);bar.pack(side='bottom',fill='x',pady=(10,0))
detail=label(main,'行を選択すると詳細が表示されます',13,dim,height=4)
detail.pack(side='bottom',fill='x');detail.bind('<Configure>',lambda ev:detail.config(wraplength=max(200,ev.width-8)))
panel=box(main,white);panel.pack(fill='both',expand=True)
tree=ttk.Treeview(panel,columns=('n','k','t'),show='headings',selectmode='browse')
for col,t,w in [('n','No.',55),('k','状態',96),('t','原稿内の表記  /  タイトル',260)]:
    tree.heading(col,text=t,anchor='w');tree.column(col,width=w,stretch=col=='t')
for tag,fg in [('手入力','#815506'),('要再取得','#AD2739'),('取得',sea),('再利用',sea)]:tree.tag_configure(tag,foreground=fg)
scroll=ttk.Scrollbar(panel,command=tree.yview);scroll.pack(side='right',fill='y')
tree.configure(yscrollcommand=scroll.set);tree.pack(fill='both',expand=True);tree.bind('<<TreeviewSelect>>',selected)
empty=box(panel,white);empty.place(relx=.48,rely=.56,anchor='center')
label(empty,'PMID・DOI 対応',20,ink,True).pack()
label(empty,'Word 原稿に次のように入力してください',14,dim).pack(pady=5)
label(empty,'PMID    [[11479568]]',14,sea,True).pack()
label(empty,'DOI    [[10.1038/90802]]',14,sea,True).pack()
label(empty,'複数引用    [[4912319_Nomura, 7038683_Nierhaus]]',13,dim).pack(pady=4)
controls()
r.bind('<Control-s>',lambda ev:save_db())
r.bind('<Control-Shift-S>',lambda ev:save_db(True))
r.bind('<Control-r>',revise_word)
r.protocol('WM_DELETE_WINDOW',lambda:r.destroy() if discard() else None)
r.mainloop()
