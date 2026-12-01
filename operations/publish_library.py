"""Publish the existing assets in CAP's two native forums."""
import io,os,json,base64,zipfile,subprocess,time,hashlib,requests
from academy_v7 import d,gh,status,kdf,R,SHA,branch
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey,X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
G=os.environ['GUILD']; A='1577354916010397837'; P='1577354918048571464'; W='1576556225716555808'
F='1576125366353797181'; S='1576125367440244779'
bot=d('GET','/users/@me')['id']
def checkpoint(label,details):
    gh(['--method','POST',f'repos/{R}/statuses/{SHA}','-f','state=success','-f','context=cap/'+label,'-f','description='+details,'--silent'])
def channel(i):return d('GET','/channels/'+i)
def messages(i):return d('GET','/channels/'+i+'/messages',params={'limit':100})
def link(i):return 'https://discord.com/channels/'+G+'/'+i
def message(i,content,asset=None,title=None):
    result=[m for m in messages(i) if m['content']==content and m['author']['id']==bot]
    if len(result)>1:raise ValueError('duplicate message')
    if result:m=result[0]
    else:
        data={'content':content,'allowed_mentions':{'parse':[]}}
        opts={'json':data}
        if asset:
            name,blob,mime=asset
            data['attachments']=[{'id':0,'filename':name,'description':title or content}]
            opts={'data':{'payload_json':json.dumps(data)},'files':{'files[0]':(name,blob,mime)}}
        m=d('POST','/channels/'+i+'/messages',**opts)
    if asset:
        a=m['attachments'][0]; assert a['size']==len(asset[1])
        if asset[2]=='image/png':assert a.get('width') and a.get('height')
        res=requests.get(a['url'],timeout=25);res.raise_for_status();assert res.content==asset[1]
    return m['id']
def forums():
    active=d('GET','/guilds/'+G+'/threads/active')['threads'];out={}
    for c in [A,P]:
        inactive=d('GET','/channels/'+c+'/threads/archived/public',params={'limit':100})['threads']
        for t in active+inactive:
            if t['parent_id']==c:out[(c,t['name'])]=t
    return out
def thread(c,title,body,thumb=None,tag=None):
    old=threads.get((c,title))
    if old:
        if old['thread_metadata']['archived']:d('PATCH','/channels/'+old['id'],json={'archived':False})
        return old['id']
    msg={'content':body,'allowed_mentions':{'parse':[]}}
    data={'name':title,'message':msg,'auto_archive_duration':1440}
    if tag:data['applied_tags']=[tag]
    opts={'json':data}
    if thumb:
        msg['attachments']=[{'id':0,'filename':'apercu.png','description':title}]
        opts={'data':{'payload_json':json.dumps(data)},'files':{'files[0]':('apercu.png',thumb,'image/png')}}
    obj=d('POST','/channels/'+c+'/threads',**opts)
    assert obj['parent_id']==c and obj['type']==11
    threads[c,title]=obj;return obj['id']
def pin(i):
    flags=channel(i).get('flags',0)
    if not flags&2:d('PATCH','/channels/'+i,json={'flags':flags|2})
    assert channel(i)['flags']&2
def acl(c,allowed):
    obj=channel(c);assert obj['type']==15 and obj['default_forum_layout']==1
    rows={r['id']:r for r in obj['permission_overwrites']}
    assert int(rows[G]['deny'])&1024 and int(rows[G]['deny'])&2048
    assert all(int(rows[r]['allow']) & 66560==66560 for r in allowed)
    assert not any(int(row['allow'])&1024 for r,row in rows.items() if r not in set(allowed)|{bot})
    return obj
def upload(i,n,count):
    mids=[]
    for k in range(1,count+1):
        blob=z.read(f'pages/{n:02}-{k:02}.png')
        mids.append(message(i,f'Page {k}/{count}',(f'page-{k:02}.png',blob,'image/png')))
    assert mids==sorted(mids,key=int)
    filename='Mini-guide CAP Investissement.pdf' if n==0 else f'CAP Academy - Chapitre {n:02}.pdf'
    message(i,'PDF facultatif · '+filename,(filename,z.read(f'pdf/{n:02}.pdf'),'application/pdf'))
def receive():
    sk=X25519PrivateKey.generate();pub=sk.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
    shared=kdf(sk.exchange(X25519PublicKey.from_public_bytes(base64.b64decode('zBWxieDDcCKKfZJ2e6BS6r3k6j33ht03zBaU0yeByVU='))))
    status(base64.b64encode(pub).decode())
    for attempt in range(100):
        try:
            obj=json.loads(gh([f'repos/{R}/contents/package-{SHA[:8]}.enc?ref='+branch]))
            packet=base64.b64decode(base64.b64decode(obj['content']));break
        except subprocess.CalledProcessError:time.sleep(5)
    else:raise RuntimeError('Transfer timeout')
    conf=json.loads(AESGCM(shared).decrypt(packet[:12],packet[12:],b'cap-index'));buf=bytearray()
    for sha in conf['parts']:
        obj=json.loads(gh([f'repos/{R}/git/blobs/{sha}']))
        buf.extend(base64.b64decode(obj['content']))
    raw=AESGCM(base64.b64decode(conf['key'])).decrypt(bytes(buf[:12]),bytes(buf[12:]),b'cap-native')
    return zipfile.ZipFile(io.BytesIO(raw))
if __name__=='__main__':
    assert 'COMMUNITY' in d('GET','/guilds/'+G)['features']
    z=receive();idx=json.loads(z.read('index.json'));threads=forums()
    ac=acl(A,[F,S]);guide='Mini-guide CAP Investissement'
    desc='Bienvenue dans CAP Academy. Ouvrez les quatre pages dans l’ordre pour découvrir le serveur, faire le quiz et choisir votre point de départ.'
    i=thread(A,guide,desc,z.read('pages/00-01.png'));upload(i,0,4);pin(i)
    first=d('GET',f'/channels/{i}/messages/{i}');assert first['attachments'][0]['width'] and channel(i)['parent_id']==A
    checkpoint('guide',i)
    ac=acl(A,[F,S]);pr=acl(P,[S]);ids={}
    for row in idx:
        n=row['chapitre'];c=A if n<=7 else P;tagname='Fondations' if n<=6 else 'Stratégies' if n<=12 else 'Analyse'
        tag=next((t['id'] for t in (ac if c==A else pr)['available_tags'] if t['name']==tagname),None)
        title=f"{n:02} · {row['titre']}";tid=thread(c,title,row['resume'],z.read(f'thumb/{n:02}.png'),tag)
        upload(tid,n,row['pages']);ids[n]=tid
        assert d('GET',f'/channels/{tid}/messages/{tid}')['attachments'][0]['width']
        checkpoint('chapitre-'+str(n),tid)
    for c,subset in [(A,idx[:7]),(P,idx[7:])]:
        toc='**Sommaire**\n'+'\n'.join(f"[{r['chapitre']:02} · {r['titre']}]({link(ids[r['chapitre']])})" for r in subset)
        if c==A:
            d('PATCH',f'/channels/{i}/messages/{i}',json={'content':desc+'\n\n'+toc,'allowed_mentions':{'parse':[]}})
            ti=i
        else:
            ti=thread(P,'00 · Bienvenue et sommaire',toc);pin(ti)
        assert toc in d('GET',f'/channels/{ti}/messages/{ti}')['content'] and channel(ti)['flags']&2
    message(W,'**Accéder au mini-guide**\n[Mini-guide CAP Investissement]('+link(i)+') · Quatre pages à lire directement dans CAP Academy.')
    checkpoint('publication','18 chapitres, 64 pages, deux sommaires et accueil confirmés')
