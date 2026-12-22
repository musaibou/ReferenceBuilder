import html,sqlite3,json,re,webbrowser,tempfile,os
from pathlib import Path
from urllib.parse import quote
from xml.etree import ElementTree as ET
import archive as ar
def h(s):return html.escape(str(s or ''))
def shortnames(raw,kind,k):
    people=[]
    if kind=='pmid':
        meta,_=ar.verified_xml(raw,k)
        for a in ET.fromstring(raw).findall('./PubmedArticle/MedlineCitation/Article/AuthorList/Author'):
            people.append((ar.txt(a.find('LastName')),ar.txt(a.find('Initials')),ar.txt(a.find('CollectiveName'))))
    else:
        meta,_=ar.from_json(raw)
        obj=json.loads(raw)
        for a in (obj['data']['attributes'].get('creators') if 'data' in obj else obj['message'].get('author')) or []:
            given=a.get('given') or a.get('givenName') or ''
            people.append((a.get('family') or a.get('familyName'),''.join(x[0] for x in re.findall(r'[^\W\d_]+',given)),a.get('name')))
    names=[h(last)+(', '+h(' '.join(i+'.' for i in ini if i.isalpha())) if ini else '') if last else h(group) for last,ini,group in people]
    if len(names)>5:author=names[0]+' <i>et al.</i>'
    elif len(names)>1:author=', '.join(names[:-1])+' &amp; '+names[-1]
    else:author=''.join(names)
    return author,meta.get('abstract') or ''
def render(blob,name):
    c=sqlite3.connect(':memory:')
    try:
        c.deserialize(blob);c.row_factory=sqlite3.Row
        c.execute('pragma trusted_schema=off')
        if c.execute('pragma application_id').fetchone()[0]!=731010:raise ValueError('Reference Builder のSQLiteを選択してください。')
        records=c.execute('select * from references_data order by num').fetchall()
        q=lambda s,n:c.execute(s,(n,)).fetchall()
        cards=[]
        for d in records:
            n=int(d['num']);ok=d['status']=='ok'
            lines=q('select original from citations where num=? order by pos',n)
            original=' ／ '.join(dict.fromkeys(h(x[0]) or '（空欄）' for x in lines))
            by=', '.join(h(x[0]) for x in q('select name from authors where num=? order by seq',n))
            links=''
            if d['pmid'] and d['pmid'].isdigit():links+=f'<a href="https://pubmed.ncbi.nlm.nih.gov/{d["pmid"]}/" target="_blank" rel="noreferrer">PMID {h(d["pmid"])} ↗</a>'
            if d['doi']:links+=f'<a href="https://doi.org/{quote(d["doi"],safe="/")}" target="_blank" rel="noreferrer">DOI {h(d["doi"])} ↗</a>'
            if ok:
                title=h(d['title']);year=h(d['year']);journal=h(d['abbr'] or d['journal'])
                vol=h(d['volume']);issue=h(d['issue']);pages=h(d['pages'])
                raw=q('select body,kind,identifier from raw_data where num=?',n)
                try:author,abstract=shortnames(*raw[0])
                except Exception:author,abstract=by,''
                info=' · '.join(x for x in [year,journal,(vol+(' ('+issue+')' if issue else '')).strip(),pages] if x)
                body=f'<div class="info">{info}</div><h2>{title}</h2><div class="by">{by}</div>'
                if abstract:body+='<details><summary>要旨を読む</summary><p>'+h(abstract)+'</p></details>'
                ref=(author or by).rstrip('.')+'. '+title.rstrip('.')+'. <i>'+journal+'</i> <b>'+vol+'</b>'+(', '+pages if pages else '')+(' ('+year+')' if year else '')+'.'
            else:
                ref=h(d['placeholder']) or '（空欄）'
                flag='手入力' if d['status']=='manual' else '要再取得'
                body=f'<div class="info">{flag}</div><h2>{ref}</h2>{h(d["error"])}'
            cards.append(f'<article data-status="{h(d["status"])}"><span>{n:02}</span><div><div class="card">{body}<footer>{links}<small>引用 {len(lines)} 回　{original}</small></footer></div><div class="ref">{ref}</div></div></article>')
        return TEMPLATE.replace('@@N@@',str(len(cards))).replace('@@M@@',str(sum(x['status']!='ok' for x in records))).replace('@@NAME@@',h(name).replace('@','&#64;')).replace('@@CARDS@@',''.join(cards))
    finally:c.close()
def show(blob,name):
    text=render(blob,name)
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',prefix='ReferenceBuilder-',suffix='.html',delete=False) as f:f.write(text)
    if os.name=='nt':os.startfile(f.name)
    else:webbrowser.open(Path(f.name).as_uri())
TEMPLATE=r"""<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>文献一覧 | @@NAME@@</title><style>
*{box-sizing:border-box}body{margin:0;background:#F6F8F4;color:#172343;font:15px/1.6 system-ui,sans-serif}header{background:#1A2E78;color:white;border-top:5px solid #6B8E23;border-image:linear-gradient(90deg,#6B8E23 0 70%,#FFDB58 70%) 1}main,header div,nav div{max-width:1020px;margin:auto;padding:20px 26px}strong{font-size:12px;letter-spacing:2px;color:#FFFFFF}h1{margin:5px 0;font-size:26px}header small{font-weight:600;color:#FFFFFF;overflow-wrap:anywhere}nav{position:sticky;top:0;background:#F6F8F4;border-bottom:1px solid #E3E8DD;z-index:1}nav div{display:flex;flex-wrap:wrap;gap:8px;padding-block:12px;align-items:center}
input,button,select{border:1px solid #DAE1D1;border-radius:7px;background:white;color:inherit;padding:9px;font:inherit;font-size:14px}input{flex:1;min-width:140px}button,summary{cursor:pointer}button.on{color:#172343;background:#FFDB58;border-color:#FFDB58}article{display:grid;grid-template-columns:42px 1fr;background:white;padding:21px;margin-bottom:13px;border-radius:12px;border:1px solid #DBE2D3;overflow-wrap:anywhere}article[hidden]{display:none}span{font-weight:700;color:#738694;font-variant-numeric:tabular-nums}.info,summary,a{color:#456014;font-weight:600;font-size:14px}h2{font-size:19px;line-height:1.35;margin:6px 0}.by{color:#4a6070}footer{margin-top:10px;display:flex;flex-wrap:wrap;gap:5px 16px;align-items:center}a{text-decoration:none}a:hover{text-decoration:underline}small{color:#657987}details{margin-top:8px}p{white-space:pre-wrap}.ref,.compact .card{display:none}.compact .ref{display:block;font:17px/1.55 Georgia,serif}.compact article{border:none;margin:0;padding:12px 18px;border-radius:0}article:not([data-status=ok]){border-left:4px solid #6B8E23;background:#FFF9DF}article:not([data-status=ok]) .info{color:#815506}
@media print{nav,details,footer,strong{display:none}article{break-inside:avoid}header,body,header small{background:white;color:black}main{padding:0}}
</style><header><div><strong>REFERENCE BUILDER　 /　 LIBRARY</strong><h1>文献一覧　@@N@@ 件</h1><small>@@NAME@@　 · 　引用順　 · 　手入力・要再取得 @@M@@ 件</small></div></header>
<nav><div><input id="search" placeholder="著者・タイトル・年・PMID・メモで検索"><select id="filter"><option value="">すべて</option><option value="ok">取得済み</option><option value="manual">手入力</option><option value="error">要再取得</option></select><button id="list" class="on">一覧</button><button id="refs">引用形式（概略）</button><button onclick="window.print()">印刷</button><small id="count"></small></div></nav>
<main>@@CARDS@@</main><script>
const $=id=>document.getElementById(id);
function mode(v){document.body.classList.toggle('compact',v);$('list').classList.toggle('on',!v);$('refs').classList.toggle('on',v)}
$('refs').onclick=()=>mode(true);$('list').onclick=()=>mode(false);
function update(){let n=0;const terms=$('search').value.toLowerCase().trim().split(/\s+/),f=$('filter').value;
document.querySelectorAll('article').forEach(a=>{a.hidden=!!((f&&a.dataset.status!==f)||terms.some(t=>!a.textContent.toLowerCase().includes(t)));if(!a.hidden)n++});$('count').textContent=n+' 件'}
$('search').oninput=update;$('filter').onchange=update;update()</script></html>"""
