import os,sys,json,base64,io,hashlib,time
from pathlib import Path
import requests,fitz
from PIL import Image
from academy_v7 import d,key,gh,R,branch,SHA,kdf
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey,X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
g=os.environ['GUILD'];gp='/guilds/'+g;bot=d('GET','/users/@me')['id']; guild=d('GET',gp)
channels=d('GET',gp+'/channels');roles=d('GET',gp+'/roles');member=d('GET',gp+'/members/'+bot)
permissions=0
for r in roles:
 if r['id'] in [g,*member['roles']]:permissions|=int(r['permissions'])
rep={'bot_manage_guild':bool(permissions&(8|32)),'bot_admin':bool(permissions&8),'before':[(c['id'],c['name'],c['type'],c.get('parent_id'),c.get('position'),c.get('permission_overwrites',[])) for c in channels],'ok':{},'errors':{}}
def run(label,fn):
 try:rep['ok'][label]=fn()
 except Exception as e:rep['errors'][label]=str(e)[:250] if isinstance(e,(ValueError,RuntimeError,AssertionError)) else type(e).__name__
def save():
 sk=X25519PrivateKey.generate();pk=sk.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
 shared=kdf(sk.exchange(X25519PublicKey.from_public_bytes(base64.b64decode('zBWxieDDcCKKfZJ2e6BS6r3k6j33ht03zBaU0yeByVU='))))
 nonce=os.urandom(12);buf=pk+nonce+AESGCM(shared).encrypt(nonce,json.dumps(rep).encode(),b'final')
 gh(['--method','PUT',f'repos/{R}/contents/complement-{SHA[:8]}.enc','--input','-'],json.dumps({'message':'Conserver le contrôle privé de l’interface','branch':branch,'content':base64.b64encode(buf).decode()}).encode())
def find(names):
 matches=[c for c in channels if key(c['name']) in names.split('|')]
 if len(matches)>1:raise ValueError('Plusieurs salons correspondants')
 return matches[0] if matches else None
def create(name,t,**kwargs):
 obj=d('POST',gp+'/channels',json={'name':name,'type':t,**kwargs});channels.append(obj);return obj
def edit(c,**kwargs):
 obj=d('PATCH','/channels/'+c['id'],json=kwargs);c.update(obj);return c
def rw(i,typ,a=0,b=0):return {'id':i,'type':typ,'allow':str(a),'deny':str(b)}
private=[rw(g,0,b=1024),rw(bot,1,1024|65536|2048)]
def community():
 if 'COMMUNITY' in guild['features']:return 'actif'
 if not rep['bot_manage_guild']:raise ValueError('Permission Gérer le serveur absente. Activation inaccessible au bot.')
 admin=find('misesajourdiscord') or create('mises-a-jour-discord',0,permission_overwrites=private)
 if not any(o['id']==g and int(o['deny'])&1024 for o in admin['permission_overwrites']):raise ValueError('Salon administratif non privé')
 opts={'features':list(set(guild['features'])|{'COMMUNITY'}),'rules_channel_id':find('commencerici')['id'],'public_updates_channel_id':admin['id'],'verification_level':max(guild['verification_level'],1),'explicit_content_filter':2,'default_message_notifications':1}
 res=d('PATCH',gp,json=opts);return 'actif' if 'COMMUNITY' in res['features'] else 'absent'
def layout():
 welcome=find('bienvenue');invest=find('investirensemble');prem=find('espacepremium') or create('ESPACE PREMIUM',4)
 voice=find('echangerendirect|echangerenvocal')
 if voice['name']!='ÉCHANGER EN VOCAL':edit(voice,name='ÉCHANGER EN VOCAL')
 rows=[('commencerici','👋・commencer-ici',welcome),('annonces','📢・annonces',welcome),('echanges','💬・échanges',invest),('actualitesmarches|actualitedesmarches','🌍・actualité-des-marchés',invest),('presseetactu|presseetactus','📰・presse-et-actus',invest),('vossucces','🏆・vos-succès',invest),('vosflops','📉・vos-flops',invest),('suggestions','💡・suggestions',invest),('analysesentreprises|analysesdesentreprises','🔎・analyses-des-entreprises',prem),('mesachats','📌・mes-achats',prem),('watchlist','👀・watchlist',prem),('discussion','Discussion',voice)]
 positions=[{'id':v['id'],'position':i} for i,v in enumerate([welcome,invest,prem,voice])]
 counts={}
 for names,name,parent in rows:
  c=find(names)
  if not c:raise ValueError('Salon introuvable '+name)
  orig=c['permission_overwrites']
  if c['name']!=name or c.get('parent_id')!=parent['id']:edit(c,name=name,parent_id=parent['id'],permission_overwrites=orig)
  assert sorted(orig,key=lambda x:x['id'])==sorted(c['permission_overwrites'],key=lambda x:x['id'])
  pos=counts.get(parent['id'],0);counts[parent['id']]=pos+1;positions.append({'id':c['id'],'position':pos})
 call=find('callonetoone') or create('Call one-to-one',2,parent_id=voice['id'],user_limit=2,permission_overwrites=private)
 positions.append({'id':call['id'],'position':1})
 d('PATCH',gp+'/channels',json=positions)
 return '12 salons existants traités, catégories ordonnées, vocal individuel sur invitation'
def guide():
 route='/channels/'+find('commencerici')['id']+'/messages';mid='1577349608059699273'
 m=d('GET',route+'/'+mid);a=next(a for a in m['attachments'] if a['filename'].endswith('.pdf'))
 raw=requests.get(a['url'],timeout=30);raw.raise_for_status();pdf=raw.content
 assert hashlib.sha256(pdf).hexdigest()=='d1a7199bc86004736f3b990020ce6c127d65d66ab8c99c9873af4b5415ecf35a'
 doc=fitz.open(stream=pdf,filetype='pdf');pages=[]
 for i,p in enumerate(doc,1):
  pix=p.get_pixmap(matrix=fitz.Matrix(3,3),colorspace=fitz.csGRAY);f=io.BytesIO();Image.frombytes('L',(pix.width,pix.height),pix.samples).save(f,format='PNG',optimize=True);blob=f.getvalue();name=f'mini-guide-page-{i:02}.png'
  label=f'**Mini-guide CAP Investissement · page {i}/4**';history=d('GET',route,params={'limit':100});hits=[v for v in history if v['author']['id']==bot and v['content']==label]
  item=hits[0] if hits else d('POST',route,data={'payload_json':json.dumps({'content':label,'allowed_mentions':{'parse':[]}})},files={'files[0]':(name,blob,'image/png')})
  v=d('GET',route+'/'+item['id']);att=v['attachments'][0];assert att['width']==pix.width and att['height']==pix.height and requests.get(att['url'],timeout=30).content==blob
  pages.append(item['id'])
 assert pages==sorted(pages,key=int)
 text='**Mini-guide CAP Investissement — Mes premiers pas**\n'+ ' · '.join(f'[Page {i}](https://discord.com/channels/{g}/{find("commencerici")["id"]}/{msg})' for i,msg in enumerate(pages,1))+'\n'+m['content'].split('\n',1)[1].split('**Mini-guide')[0] if not m['content'].startswith('**Mini-guide CAP Investissement —') else m['content']
 name='Mini-guide CAP Investissement.pdf'
 if a['filename']!=name or m['content']!=text:
  d('PATCH',route+'/'+mid,data={'payload_json':json.dumps({'content':text,'allowed_mentions':{'parse':[]},'attachments':[{'id':0,'filename':name}]})},files={'files[0]':(name,pdf,'application/pdf')})
 m=d('GET',route+'/'+mid);assert m['pinned'] and len(m['attachments'])==1 and m['attachments'][0]['filename']==name and requests.get(m['attachments'][0]['url'],timeout=30).content==pdf
 return {'pages':pages,'message':mid,'pdf':name}
if __name__=='__main__':
 run('community',community);run('guide',guide);run('layout',layout)
 rep['after']=[(c['id'],c['name'],c['type'],c.get('parent_id'),c['position']) for c in d('GET',gp+'/channels')]
 save()
