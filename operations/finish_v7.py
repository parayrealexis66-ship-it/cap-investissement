"""Complete the V7 welcome links and check existing member permissions."""
from academy_v7 import d,key,gh,R,branch,SHA,kdf
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey,X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import os,json,base64,re
g=os.environ['GUILD'];gp='/guilds/'+g
cs=d('GET',gp+'/channels');channels={key(c['name']):c for c in cs}
roles={r['id']:r for r in d('GET',gp+'/roles')};free=next(i for i,r in roles.items() if key(r['name'])=='membreconfirme')
def path(name):return '/channels/'+channels[name]['id']
def url(name,m):return 'https://discord.com/channels/'+g+'/'+channels[name]['id']+'/'+m
def history(name):
    before=None
    while True:
        params={'limit':100}
        if before:params['before']=before
        batch=d('GET',path(name)+'/messages',params=params);yield from batch
        if len(batch)<100:return
        before=batch[-1]['id']
def effective(c,rid):
    p=int(roles[g]['permissions'])|int(roles[rid]['permissions'])
    if p&8:return -1
    for target in [g,rid]:
        row=next((x for x in c['permission_overwrites'] if x['id']==target),{})
        p=(p&~int(row.get('deny',0)))|int(row.get('allow',0))
    return p
rep={}
def run(label,fn):
    try:rep[label]=fn()
    except Exception as e:rep[label]={'erreur':str(e) if isinstance(e,ValueError) else type(e).__name__}
def news():
    name='actualitesmarches';c=channels[name];before=c['permission_overwrites'];rep['news_backup']=before
    messages=list(history(name))
    rep['audit_flux']={'total':len(messages),'hors_bot':sum(not(m['author'].get('bot') or m.get('webhook_id')) and m['type']==0 for m in messages)}
    # Past manual member posts, account documents or non-news attachments require review before broader access.
    if any((m['type']==0 and not(m['author'].get('bot') or m.get('webhook_id'))) or any(not re.fullmatch(r'[0-9]{2}-actualite\.png',a['filename']) for a in m['attachments']) for m in messages):return 'Historique à examiner en privé avant ouverture'
    row=next(x for x in before if x['id']==free)
    d('PUT',path(name)+'/permissions/'+free,json={'type':0,'allow':str(int(row['allow'])|66560),'deny':str(int(row['deny'])&~66560)})
    p=effective(d('GET',path(name)),free)
    return {'free_view':bool(p&1024),'free_history':bool(p&65536),'free_send':bool(p&2048)}
def invite():
    name='commencerici';items=d('GET',path(name)+'/invites')
    candidates=[i for i in items if not i.get('max_age') and not i.get('max_uses') and not i.get('temporary')]
    inv=candidates[0] if candidates else d('POST',path(name)+'/invites',json={'max_age':0,'max_uses':0,'temporary':False,'unique':False})
    check=d('GET','/invites/'+inv['code']);assert check['guild']['id']==g and check['channel']['id']==channels[name]['id']
    return inv['code']
def how():
    name='commencerici';messages=list(history(name))
    guide=next(m for m in messages if m['content'].startswith('**Votre mini-guide CAP Investissement**'))
    broker=next(m for m in messages if m['content'].startswith('**Comparer les courtiers**'))
    newslink='<#'+channels['actualitesmarches']['id']+'>'; analysis='<#'+channels['analysesentreprises']['id']+'>'
    body=guide['content'].split('J’investis déjà')[0]+'J’investis déjà → consultez '+newslink+' ou '+analysis+' selon vos accès. Posez vos questions dans <#'+channels['echanges']['id']+'>. Vous pouvez demander au fondateur un entretien pédagogique de 30 minutes selon ses disponibilités. [Comparer les courtiers]('+url(name,broker['id'])+').'
    p=path(name)+'/messages/'+guide['id'];d('PATCH',p,json={'content':body,'allowed_mentions':{'parse':[]}})
    m=d('GET',p);return {'verified':m['content']==body and m['pinned'] and len(m['attachments'])==1,'message':m['id']}
def basics():
    name='debuterenbourse';title='**Trois repères gratuits pour débuter**'
    hits=[m for m in history(name) if m['content'].startswith(title)]
    if not hits:
        hits=[d('POST',path(name)+'/messages',json={'content':title+'\n**Risque.** Quelle baisse pourriez-vous supporter sans devoir vendre pour financer une dépense prévue ? Gardez votre épargne de précaution disponible.\n**Fiscalité.** L’enveloppe et la date de retrait comptent. Sur un CTO, vendre et réinvestir le produit de la vente sont deux opérations distinctes. Consultez la fiche Service Public sur le PEA et la DGFiP pour votre année de cession.\n**Psychologie.** Après une forte baisse, écrivez ce qui a changé dans l’entreprise et ce qui relève de votre réaction à la perte. Comparez avec votre raisonnement initial avant de décider.\nUne question ? <#'+channels['echanges']['id']+'>.','allowed_mentions':{'parse':[]}})]
    return d('GET',path(name)+'/messages/'+hits[0]['id'])['id']
run('actualites',news);run('guide',how);run('invitation',invite);run('reperes',basics)
rep['accueil_free']={flag:bool(effective(channels['commencerici'],free)&mask) for flag,mask in [('view',1024),('history',65536),('send',2048)]}
rep['reperes_free']=bool(effective(channels['debuterenbourse'],free)&1024)
sk=X25519PrivateKey.generate();pk=sk.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
shared=kdf(sk.exchange(X25519PublicKey.from_public_bytes(base64.b64decode('zBWxieDDcCKKfZJ2e6BS6r3k6j33ht03zBaU0yeByVU='))))
nonce=os.urandom(12);buf=pk+nonce+AESGCM(shared).encrypt(nonce,json.dumps(rep).encode(),b'final')
gh(['--method','PUT',f'repos/{R}/contents/complement-{SHA[:8]}.enc','--input','-'],json.dumps({'message':'Conserver les contrôles V7 chiffrés','branch':branch,'content':base64.b64encode(buf).decode()}).encode())
