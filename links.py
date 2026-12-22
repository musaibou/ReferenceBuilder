import sqlite3
from contextlib import contextmanager
import engine as e
import archive as ar

@contextmanager
def opened(data):
    c=sqlite3.connect(':memory:')
    try:
        c.deserialize(data)
        c.execute('pragma trusted_schema=off')
        ar.require(c.execute('pragma application_id').fetchone()[0]==731010,'Reference BuilderのDBを選択してください')
        c.row_factory=sqlite3.Row
        yield c
    finally:c.close()

def rows(data):
    with opened(data) as c:
        out=[]
        for x in c.execute('select * from references_data order by num'):
            labels=[r[0] for r in c.execute('select original from citations where num=? group by original order by min(pos)',(x['num'],))]
            out.append((x['num'],dict(ok='取得',manual='手入力',error='要再取得')[x['status']],' / '.join(labels),x['title'] or x['error']))
        return out,c.execute('select count(distinct group_no) from citations').fetchone()[0]

import os,tempfile,time,secrets
from pathlib import Path
def verify(data):
    with opened(data) as c:
        ar.require(c.execute('pragma integrity_check').fetchone()[0]=='ok' and not c.execute('pragma foreign_key_check').fetchall(),'DB不整合')
        for b,h in c.execute('select body,sha256 from raw_data'):ar.require(ar.sha(b)==h,'原本の照合エラー')
    return rows(data)
def diff(old,new):
    def info(blob):
        if not blob:return {}
        with opened(blob) as c:
            return {(d['doi'] or d['pmid'] or d['placeholder'] or '空欄'+str(d['num'])):str(d['title'] or d['placeholder'] or '空欄') for d in c.execute('select * from references_data order by num')}
    a,b=info(old),info(new)
    return [v for k,v in b.items() if k not in a],[v for k,v in a.items() if k not in b]
def store(out,data,original):
    verify(data)
    def unchanged():
        if original is None:
            ar.require(not out.exists(),'新規作成には別の名前を指定してください。')
        else:
            ar.require(not any(Path(str(out)+s).exists() for s in ('-wal','-shm','-journal')) and out.read_bytes()==original,'他のアプリで使用中または変更されています。開き直してください。')
    unchanged()
    backup=None
    if original is not None:
        folder=out.parent/'ReferenceBuilder-Backups'
        folder.mkdir(exist_ok=True)
        backup=folder/(out.stem+time.strftime('-%Y%m%d-%H%M%S-')+secrets.token_hex(3)+'.sqlite3')
        with backup.open('xb') as f:f.write(original)
        ar.require(backup.read_bytes()==original,'バックアップの照合に失敗しました')
    with tempfile.NamedTemporaryFile(dir=out.parent,delete=False) as f:
        tmp=Path(f.name)
    try:
        with tmp.open('wb') as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        unchanged()
        os.replace(tmp,out)
    finally:tmp.unlink(missing_ok=True)
    return backup
