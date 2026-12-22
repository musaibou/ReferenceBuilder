import hashlib, io, json, os, re, sqlite3, tempfile, zipfile
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parent
def now(): return datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
def sha(data): return hashlib.sha256(data).hexdigest()
def require(ok,msg):
    if not ok: raise ValueError(msg)
def encode(obj): return json.dumps(obj,ensure_ascii=False,indent=2).encode()
def txt(e):
    return ' '.join(''.join(e.itertext()).split()) if e is not None else ''

def pubmed(raw,pid):
    t=ET.fromstring(raw)
    m=t.find('./PubmedArticle/MedlineCitation')
    if m is None or txt(m.find('PMID'))!=pid: raise ValueError('未収録または対象外の資料')
    a=m.find('Article')
    ids={x.get('IdType'):txt(x) for x in t.findall('./PubmedArticle/PubmedData/ArticleIdList/ArticleId')}
    def date(path):
        return '-'.join(txt(x) for x in a.findall(path+'/*'))
    def many(path): return [txt(x) for x in m.findall(path)]
    pub=date('Journal/JournalIssue/PubDate')
    online=date("ArticleDate[@DateType='Electronic']")
    year=re.search(r'\d{4}',pub or online)
    meta=dict(title=txt(a.find('ArticleTitle')) or txt(a.find('VernacularTitle')),year=year[0] if year else '',
        journal=txt(a.find('Journal/Title')),abbr=txt(a.find('Journal/ISOAbbreviation')),
        issue=txt(a.find('Journal/JournalIssue/Issue')),volume=txt(a.find('Journal/JournalIssue/Volume')),
        pages=txt(a.find('Pagination/MedlinePgn')) or txt(a.find("ELocationID[@EIdType='pii']")),
        doi=ids.get('doi') or txt(a.find("ELocationID[@EIdType='doi']")),pmcid=ids.get('pmc',''),
        publication_date=pub,electronic_date=online,types=many('Article/PublicationTypeList/PublicationType'),
        keywords=many('KeywordList/Keyword'),mesh=many('MeshHeadingList/MeshHeading/DescriptorName'),
        grants=[{y.tag:txt(y) for y in x} for x in a.findall('GrantList/Grant')],
        abstract='\n'.join((x.get('Label','')+' '+txt(x)).strip() for x in a.findall('Abstract/AbstractText')))
    authors=[]
    for x in a.findall('AuthorList/Author'):
        name=txt(x.find('CollectiveName')) or ' '.join(filter(None,[txt(x.find('ForeName')) or txt(x.find('Initials')),txt(x.find('LastName')),txt(x.find('Suffix'))]))
        authors.append((name or '名称未収録',txt(x.find("Identifier[@Source='ORCID']")),' | '.join(txt(y) for y in x.findall('AffiliationInfo/Affiliation'))))
    return meta,authors


def verified_xml(raw,pid):
    require(re.fullmatch(r'[1-9][0-9]{0,9}',pid),'PMID形式エラー')
    require(b'<!ENTITY' not in raw and len(raw)<=8000000,'XML形式またはサイズエラー')
    tree=ET.fromstring(raw)
    require(tree.tag=='PubmedArticleSet' and len(tree)==1 and tree[0].tag=='PubmedArticle','通常のPubMed論文1件のみ対応')
    require(tree.find('PubmedArticle/MedlineCitation/Article') is not None,'Articleがありません')
    return pubmed(raw,pid)

def doi_key(value):
    import urllib.parse
    s=value.strip()
    if re.match(r'^https?://(?:dx\.)?doi\.org/',s,re.I):
        s=urllib.parse.unquote(urllib.parse.urlsplit(s).path[1:])
    s=re.sub(r'^doi:\s*','',s,flags=re.I).lower()
    require(len(s)<1024 and re.fullmatch(r'10\.[0-9]{4,9}/[^\s\x00-\x1f]+',s) and not set(s.split('/')) & {'.','..'},'DOIの形式を確認してください')
    return s
def isjson(raw): return raw.lstrip().startswith(b'{')

def from_json(raw):
    payload=json.loads(raw)
    dc='data' in payload
    m=payload['data']['attributes'] if dc else payload['message']
    doi=doi_key(m.get('doi') if dc else m.get('DOI',''))
    def first(k): return (m.get(k) or [''])[0]
    def date(k):
        return '-'.join(map(str,((m.get(k) or {}).get('date-parts') or [[]])[0]))
    if dc:
        title=first('titles')['title']
        journal=(m.get('container') or {}).get('title') or m.get('publisher','')
        pub=str(m.get('publicationYear') or '')
        typ=(m.get('types') or {}).get('resourceTypeGeneral','')
        abstract=next((x.get('description') for x in m.get('descriptions',[]) if x.get('descriptionType')=='Abstract'),'')
        kw=[x.get('subject','') for x in m.get('subjects',[])]
    else:
        title=first('title')
        journal=first('container-title') or m.get('publisher','')
        pub=date('published-print') or date('published') or date('issued') or date('published-online')
        typ=m.get('type','')
        abstract=m.get('abstract')
        kw=m.get('subject',[])
    require(bool(title),'タイトル欠落')
    meta=dict(source='DataCite' if dc else 'Crossref',pmid='',title=title,year=pub[:4],journal=journal,abbr=first('short-container-title') or journal,
        issue=str(m.get('issue') or ''),volume=str(m.get('volume') or ''),pages=str(m.get('page') or m.get('article-number') or ''),
        doi=doi,pmcid='',publication_date=pub,electronic_date=date('published-online'),types=[typ],keywords=kw,mesh=[],grants=m.get('funder',m.get('fundingReferences',[])),abstract=abstract or '')
    authors=[]
    for x in m.get('creators' if dc else 'author',[]) or []:
        name=' '.join(filter(None,[x.get('givenName' if dc else 'given'),x.get('familyName' if dc else 'family'),x.get('suffix')])) or x.get('name') or '名称未収録'
        oid=x.get('ORCID') or next((z.get('nameIdentifier') for z in x.get('nameIdentifiers',[]) if z.get('nameIdentifierScheme')=='ORCID'),'')
        aff=' | '.join((v if isinstance(v,str) else v.get('name') or '') for v in x.get('affiliation',[]) or [])
        authors.append((name,oid or '',aff))
    return meta,authors
