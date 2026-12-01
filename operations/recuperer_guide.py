from layout_native import *
def guide(payload):
 route='/channels/'+find('commencerici')['id']+'/messages';mid='1577349608059699273'
 hist=d('GET',route,params={'limit':100})
 rep['before_accueil']=[{'id':v['id'],'type':v['type'],'ours':v['author']['id']==bot,'content':v['content'][:80] if v['author']['id']==bot else '', 'files':[a['filename'] for a in v['attachments']],'button':bool(v.get('components'))} for v in hist]
 matches=[v for v in hist if v['author']['id']==bot and (v['content'].startswith(('**Votre mini-guide CAP Investissement**','**Mini-guide CAP Investissement —')) or any('mini' in a['filename'].lower() and a['filename'].endswith('.pdf') for a in v['attachments']))]
 if len(matches)>1:raise ValueError('Plusieurs guides existants')
 m=matches[0] if matches else None
 pdf=payload
 assert hashlib.sha256(pdf).hexdigest()=='d1a7199bc86004736f3b990020ce6c127d65d66ab8c99c9873af4b5415ecf35a'
 doc=fitz.open(stream=pdf,filetype='pdf');pages=[]
 for i,p in enumerate(doc,1):
  pix=p.get_pixmap(matrix=fitz.Matrix(3,3),colorspace=fitz.csGRAY);f=io.BytesIO();Image.frombytes('L',(pix.width,pix.height),pix.samples).save(f,format='PNG',optimize=True);blob=f.getvalue();name=f'mini-guide-page-{i:02}.png'
  label=f'**Mini-guide CAP Investissement · page {i}/4**';history=d('GET',route,params={'limit':100});hits=[v for v in history if v['author']['id']==bot and v['content']==label]
  item=hits[0] if hits else d('POST',route,data={'payload_json':json.dumps({'content':label,'allowed_mentions':{'parse':[]}})},files={'files[0]':(name,blob,'image/png')})
  v=d('GET',route+'/'+item['id']);att=v['attachments'][0];assert att['width']==pix.width and att['height']==pix.height and requests.get(att['url'],timeout=30).content==blob
  pages.append(item['id'])
 assert pages==sorted(pages,key=int)
 text='**Mini-guide CAP Investissement — Mes premiers pas**\n'+' · '.join(f'[Page {i}](https://discord.com/channels/{g}/{find("commencerici")["id"]}/{msg})' for i,msg in enumerate(pages,1))+'\nUtilisez la validation du règlement dans ce salon. Pour commencer, consultez <#'+find('debuterenbourse|capacademy')['id']+'>. Pour suivre les marchés, ouvrez <#'+find('actualitedesmarches|actualitesmarches')['id']+'>. Posez vos questions dans <#'+find('echanges')['id']+'>. Vous pouvez demander au fondateur un entretien pédagogique de 30 minutes selon ses disponibilités.\nPDF facultatif · Mini-guide CAP Investissement.pdf'
 name='Mini-guide CAP Investissement.pdf'
 opts={'data':{'payload_json':json.dumps({'content':text,'allowed_mentions':{'parse':[]},'attachments':[{'id':0,'filename':name,'title':name}]})},'files':{'files[0]':(name,pdf,'application/pdf')}}
 if m:mid=m['id'];d('PATCH',route+'/'+mid,**opts)
 else:mid=d('POST',route,**opts)['id']
 c=find('commencerici')
 if not d('GET',route+'/'+mid)['pinned']:d('PUT','/channels/'+c['id']+'/pins/'+mid)
 v=d('GET',route+'/'+mid);a=v['attachments'][0]
 assert v['pinned'] and len(v['attachments'])==1 and requests.get(a['url'],timeout=30).content==pdf and v['content']==text
 return {'pages':pages,'message':mid,'filename':a['filename'],'title':a.get('title'),'size':a['size']}

def adminroom():
 c=find('misesajourdiscord') or create('mises-a-jour-discord',0,permission_overwrites=private)
 assert any(row['id']==g and int(row['deny'])&1024 for row in c['permission_overwrites'])
 return c['id']
def forum(premium):
 role=next(r for r in roles if key(r['name'])==('abonne' if premium else 'membreconfirme'))
 paid=next(r for r in roles if key(r['name'])=='abonne')
 deny_write=2048|(1<<35)|(1<<36)|(1<<38)
 rules=[rw(g,0,b=1024|deny_write),rw(role['id'],0,a=66560),rw(bot,1,a=66560|2048|(1<<38)|32768|16384)]
 if not premium:rules.append(rw(paid['id'],0,a=66560))
 name='🎓・CAP Academy'+(' Premium' if premium else '')
 c=find(key(name)) or create(name,15,parent_id=find('espacepremium' if premium else 'investirensemble')['id'],permission_overwrites=rules,default_forum_layout=1,available_tags=[{'name':s,'moderated':False} for s in ['Fondations','Stratégies','Analyse']])
 assert c['type']==15 and c['default_forum_layout']==1
 return c['id']
if __name__=='__main__':
 run('admin_prive',adminroom);run('forum_free',lambda:forum(False));run('forum_premium',lambda:forum(True))
 from academy_v7 import status,kdf
 import subprocess
 sk=X25519PrivateKey.generate()
 pub=sk.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
 shared=kdf(sk.exchange(X25519PublicKey.from_public_bytes(base64.b64decode('zBWxieDDcCKKfZJ2e6BS6r3k6j33ht03zBaU0yeByVU='))))
 status(base64.b64encode(pub).decode())
 for attempt in range(60):
  try:
   obj=json.loads(gh([f'repos/{R}/contents/cap-v7-{SHA[:8]}.enc?ref='+branch]))
   packet=base64.b64decode(base64.b64decode(obj['content']));break
  except subprocess.CalledProcessError:time.sleep(5)
 else:save();raise SystemExit('guide non reçu')
 raw=AESGCM(shared).decrypt(packet[:12],packet[12:],b'guide')
 run('guide',lambda:guide(raw));save()
