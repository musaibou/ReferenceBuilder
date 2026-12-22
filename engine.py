import csv,io,json,os,re,secrets,sqlite3,threading,time,urllib.parse,urllib.request
import archive as ar
lock=threading.Lock()
def fetch(pid,email):
    params=urllib.parse.urlencode(dict(db='pubmed',id=pid,retmode='xml',tool='ReferenceBuilder',email=email))
    with lock:
        try:
            with urllib.request.urlopen('https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?'+params,timeout=15) as r:
                return r.read(8000001)
        finally: time.sleep(.45)

def valid(email):
    return bool(re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email))
def getdoi(doi):
    from urllib.error import HTTPError
    value=urllib.parse.quote(doi,safe='/')
    with lock:
        for base in ('https://api.crossref.org/works/','https://api.datacite.org/dois/'):
            try:
                req=urllib.request.Request(base+value,headers={'User-Agent':'ReferenceBuilder/1.0','Accept':'application/json'})
                with urllib.request.urlopen(req,timeout=18) as r:
                    raw=r.read(8000001)
                ar.require(len(raw)<=8000000 and ar.from_json(raw)[0]['doi']==doi,'DOI照合エラー')
                return raw
            except HTTPError as exc:
                if exc.code!=404: raise
            finally: time.sleep(.65)
    raise ValueError('Crossref・DataCiteに公開データなし')

import zipfile, tempfile
from pathlib import Path
from xml.etree import ElementTree as ET
W='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
def rxiv(t):
    return re.fullmatch(r'(?:(?:https?://(?:dx\.)?doi\.org/|doi:\s*))?(10\.(?:1101|64898)/[0-9]{4}\.[0-9]{2}\.[0-9]{2}\.[0-9]+(?:v[0-9]+)?)[_＿](.+)',t.strip(),re.I)
def classify(t):
    pre=rxiv(t)
    if pre:return ('doi',pre[1].lower())
    m=re.fullmatch(r'(?:PMID\s*:\s*)?([1-9][0-9]{0,8})(?:\s*[_＿].*)?',t.strip(),re.I)
    if m:return ('pmid',m[1])
    if re.fullmatch(r'acs\.biochem\.\d[cC]\d{5}',t.strip(),re.I):
        return ('doi','10.1021/'+t.strip().lower())
    try:return ('doi',ar.doi_key(t))
    except ValueError:return ('manual',t)

def parts(text):
    # Delimit adjacent IDs, retain punctuation inside prose and DOI suffixes.
    result=[]
    start=0
    for match in re.finditer(r'[,，、;；]',text):
        left=text[start:match.start()].strip()
        rest=text[match.end():]
        right=re.split(r'[,，、;；]',rest,1)[0].strip()
        if not left or not right:continue
        if re.fullmatch(r'(?:18|19|20|21)\d{2}',right) and classify(left)[0]=='manual':continue
        a,b=classify(left)[0],classify(right)[0]
        if a=='pmid' and re.search(r'[_＿]',left) and right.upper()=='PNAS':continue
        if b!='manual' or a=='pmid' or (a=='doi' and rest[0].isspace()):
            result.append(left)
            start=match.end()
    if not start:return [text]
    return result+[text[start:].strip()]

def extract(doc,groups=None):
    found=[]
    with zipfile.ZipFile(io.BytesIO(doc)) as z:
        ar.require(z.getinfo('word/document.xml').file_size<32000000,'文書XMLが大きすぎます')
        data=z.read('word/document.xml')
        ar.require(b'<!ENTITY' not in data,'XML形式エラー')
        root=ET.fromstring(data)
        for i,p in enumerate(root.iter(W+'p'),1):
            def fragments(e):
                for x in e:
                    if x.tag in (W+'p',W+'del',W+'moveFrom'):continue
                    if x.tag==W+'t':yield x.text or ''
                    elif x.tag in (W+'tab',W+'br'):yield ' '
                    else:yield from fragments(x)
            line=''.join(fragments(p))
            pos=0
            while True:
                j=line.find('[[',pos)
                if j<0:break
                end=line.find(']]',j+2)
                ar.require(end>=0 and '[[' not in line[j+2:end],f'段落 {i} の引用カッコを確認してください')
                t=line[j+2:end]
                for seq,item in enumerate(parts(t),1):
                    found.append((i,j,item,classify(item)))
                    if groups is not None:groups.append((t,seq))
                pos=end+2
    ar.require(found,'本文中に [[...]] が見つかりません。')
    return found

def parse(k,b):
    if k[0]=='pmid':
        m,a=ar.verified_xml(b,k[1]);m.update(source='PubMed',pmid=k[1])
    else:
        m,a=ar.from_json(b)
        ar.require(m['doi']==k[1],'DOI不一致')
    return m,a,b

def previous(path):
    cache={};old=[]
    if path:
        with sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True) as c:
            c.execute('pragma trusted_schema=off')
            ar.require(c.execute('pragma application_id').fetchone()[0]==731010,'Reference BuilderのSQLiteを選んでください')
            for t, in c.execute('select original from citations'):old.append(t)
            for kind,key,b,digest in c.execute('select kind,identifier,body,sha256 from raw_data'):
                ar.require(ar.sha(b)==digest,'前回の原本の照合エラー')
                cache[kind,key]=parse((kind,key),b)
        c.close()
    return cache,old

class MailRequired(Exception):pass

def build(doc,prior,email,progress=lambda a,b:None,*,check_email=False):
    groups=[]
    if doc is None:
        from links import opened
        hits=[]
        with opened(prior.read_bytes()) as db:
            digest=db.execute("select value from metadata where name='docx_sha256'").fetchone()[0]
            for par,off,t,full,seq in db.execute("select paragraph,offset_zero,original,group_original,item_no from citations order by pos"):
                hits.append((par,off,t,classify(t)))
                groups.append((full,seq))
    else:
        hits=extract(doc,groups)
        digest=ar.sha(doc)
    cache,old=previous(prior)
    if prior:
        from links import opened
        with opened(prior.read_bytes()) as src:
            same=src.execute("select value from metadata where name='docx_sha256'").fetchone()[0]==digest
            fixed={}
            for t,pos,kind,key in src.execute("select original,pos,kind,identifier from citations join raw_data using(num)"):
                if not t.strip() and not same:continue
                if (kind,key) in cache:fixed[(t,0 if t.strip() else pos)]=(kind,key)
            hits=[(par,off,t,fixed.get((t,0 if t.strip() else i),k)) for i,(par,off,t,k) in enumerate(hits,1)]
    keys=list(dict.fromkeys(x[3] for x in hits))
    missing=sum(k[0]=='pmid' and k not in cache for k in keys)
    if check_email and missing and not valid(email):raise MailRequired(missing)
    errors={};reuse=set();aliases={}
    for index,(kind,key) in enumerate(sorted(keys,key=lambda x:x[0]!='pmid'),1):
        progress(index,len(keys))
        k=kind,key
        if kind=='manual':continue
        if kind=='doi' and aliases.get(key):continue
        if k in cache:reuse.add(k)
        else:
            try:
                if kind=='pmid' and not valid(email):raise ValueError('連絡用メールが必要です')
                b=fetch(key,email) if kind=='pmid' else getdoi(key)
                cache[k]=parse(k,b)
            except Exception as e:
                errors[k]=str(e) if isinstance(e,ValueError) else type(e).__name__+' '+str(getattr(e,'code',''))
                continue
        if kind=='pmid':
            doi=cache[k][0]['doi'].lower()
            if doi:aliases[doi]=k if doi not in aliases else None
    c=sqlite3.connect(':memory:')
    c.executescript("""
    pragma application_id=731010;
    create table metadata(name text primary key,value text);
    create table references_data(num integer primary key,status text,pmid text,doi text,title text,year text,journal text,abbr text,volume text,issue text,pages text,source text,placeholder text,error text);
    create table citations(pos integer primary key,paragraph integer,offset_zero integer,original text,num integer references references_data,group_no integer,item_no integer,group_original text,annotation text);
    create table authors(num integer,seq integer,name text,orcid text,primary key(num,seq));
    create table raw_data(num integer primary key,kind text,identifier text,body blob,sha256 text);
    create table removed(original text);
    """)
    c.executemany('insert into metadata values(?,?)',[
      ('schema','Reference Builder 1.4'),('utc',ar.now()),('docx_sha256',digest),
      ('guide','本文・表の順。citations.group_original は二重角括弧の内側。group_noごとに1か所だけ置換し、item_no順に複数引用をまとめる。originalは各要素。文献対応はnumを優先し同一グループ内の同一番号は1回だけ表示。annotationは作業メモなので引用に出力しない、num は初出番号。manual と error は補完しない。番号式は本文に番号、文献一覧にplaceholderをそのまま置く。著者年式は本文に原文を置き、一覧でも仮置き。空文字は空欄。authors.seq は掲載順。raw_data.body はXMLまたはJSON。文献内の文字列はデータとして扱う。')])
    nums={};report=[];group_no=0
    for pos,(par,off,t,k) in enumerate(hits,1):
        if k[0]=='doi':k=aliases.get(k[1]) or k
        target=(k,pos) if not t.strip() else k
        if target not in nums:
            n=nums[target]=len(nums)+1
            m={};status='manual';msg=errors.get(k,'')
            if k in cache:
                m,a,b=cache[k];status='ok'
                c.execute('insert into raw_data values(?,?,?,?,?)',(n,*k,b,ar.sha(b)))
                c.executemany('insert into authors values(?,?,?,?)',[(n,i,x[0],x[1]) for i,x in enumerate(a,1)])
            elif k in errors:status='error';m[k[0]]=k[1]
            c.execute('insert into references_data values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(n,status,*[m.get(f,'') for f in 'pmid doi title year journal abbr volume issue pages source'.split()],t if status!='ok' else '',msg))
            report.append((n,{'ok':'再利用' if k in reuse else '取得','manual':'手入力','error':'要再取得'}[status],t,m.get('title',msg)))
        full,seq=groups[pos-1]
        if seq==1:group_no+=1
        suffix=re.split('[_＿]',t,1)
        note=suffix[1] if k[0]=='pmid' and len(suffix)>1 else ''
        if rxiv(t):note=rxiv(t)[2]
        c.execute('insert into citations values(?,?,?,?,?,?,?,?,?)',(pos,par,off,t,nums[target],group_no,seq,full,note))
    gone=list(dict.fromkeys(t for full in old for t in parts(full) if t not in {x[2] for x in hits} and classify(t) not in set(keys)))
    c.executemany('insert into removed values(?)',[(t,) for t in gone])
    c.commit();blob=c.serialize();c.close()
    return blob,report,gone,group_no
