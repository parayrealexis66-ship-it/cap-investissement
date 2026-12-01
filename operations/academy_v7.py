"""One-off CAP Discord V7 deployment. Only the original welcome guide is accepted."""
import base64, datetime, hashlib, io, json, os, re, subprocess, sys, time, unicodedata
from pathlib import Path
import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
R=os.environ["GITHUB_REPOSITORY"]; SHA=os.environ["GITHUB_SHA"]; branch="academy-v7-transfert"
def gh(args, data=None):
    return subprocess.check_output(["gh","api",*args],input=data).decode()
def status(desc):
    gh(["--method","POST",f"repos/{R}/statuses/{SHA}","-f","context=discord/academy-v7-transfer","-f","state=pending","-f","description="+desc,"--silent"])
def kdf(raw):
    return HKDF(algorithm=hashes.SHA256(),length=32,salt=None,info=b"CAP Discord V7 transfer").derive(raw)
def key(s):
    return "".join(c for c in unicodedata.normalize("NFKD",s.lower()) if c.isascii() and c.isalnum())
def d(method,path,**kwargs):
    for attempt in range(5):
        resp=requests.request(method,"https://discord.com/api/v10"+path,headers={"Authorization":"Bot "+os.environ["BOT_TOKEN"],"User-Agent":"DiscordBot (CAP Investissement, 7.0)"},timeout=30,**kwargs)
        if resp.status_code==429:
            time.sleep(resp.json().get("retry_after",2)+1);continue
        if not resp.ok:raise ValueError(f"Discord {method} {resp.status_code} / {resp.json().get('code','?')}")
        return resp.json() if resp.content else None
    raise ValueError("limite Discord persistante")
def main(payload,report):
    guild=os.environ["GUILD"]; gp="/guilds/"+guild
    g=d("GET",gp); chans=d("GET",gp+"/channels"); roles=d("GET",gp+"/roles")
    bot=d("GET","/users/@me")["id"]
    report.update(guild=guild,channels={c["name"]:c["id"] for c in chans},roles={r["name"]:r["id"] for r in roles if key(r["name"]) in {"membreconfirme","abonne"}},community="COMMUNITY" in g["features"],verification=g["verification_level"],content_filter=g["explicit_content_filter"],rules=g.get("rules_channel_id"),updates=g.get("public_updates_channel_id"),notifications=g["default_message_notifications"],operations={},errors={})
    def find(*names):
        matches=[c for c in chans if key(c["name"]) in names]
        if len(matches)!=1: raise ValueError("salon absent ou ambigu")
        return matches[0]
    def run(label,fn):
        try:report["operations"][label]=fn()
        except Exception as exc:report["errors"][label]=str(exc) if isinstance(exc,ValueError) else type(exc).__name__
    def history(c,limit=None):
        before=None; count=0
        while True:
            params={"limit":100}
            if before:params["before"]=before
            batch=d("GET","/channels/"+c["id"]+"/messages",params=params)
            yield from batch
            count+=len(batch)
            if len(batch)<100 or (limit and count>=limit):return
            before=batch[-1]["id"]
    def post(names,label,content,guide=False,pin=False):
        c=find(*names); route="/channels/"+c["id"]; filename="CAP_Investissement_Mini_Guide_Monochrome.pdf"
        def match(m):
            return m["content"].startswith(label) or (guide and any(a["filename"]==filename for a in m["attachments"]))
        hits=[m for m in history(c) if match(m)]
        if len(hits)>1:raise ValueError("doublons preexistants a examiner")
        if hits:
            m=hits[0]
        else:
            body={"content":label+"\n"+content,"allowed_mentions":{"parse":[]}}
            opts={"json":body}
            if guide:
                body["attachments"]=[{"id":0,"filename":filename}]
                opts={"data":{"payload_json":json.dumps(body)},"files":{"files[0]":(filename,payload,"application/pdf")}}
            m=d("POST",route+"/messages",**opts)
        msgpath=route+"/messages/"+m["id"]
        checked=d("GET",msgpath)
        if guide:
            att=next(a for a in checked["attachments"] if a["filename"]==filename)
            res=requests.get(att["url"],timeout=30);res.raise_for_status()
            if hashlib.sha256(res.content).digest()!=hashlib.sha256(payload).digest():raise ValueError("guide different")
        if pin and not checked["pinned"]:
            d("PUT",route+"/pins/"+m["id"])
            if not d("GET",msgpath)["pinned"]:raise ValueError("epinglage non confirme")
        return {"channel":c["id"],"message":m["id"],"pinned":pin,"existing":bool(hits)}
    def tag(*names):return "<#"+find(*names)["id"]+">"
    def guide():
        exchange=tag("echanges","general","exchange")
        starts=[c for c in chans if key(c["name"]) in {"debuterenbourse","reperesinvestisseur","capacademy"}]
        path=(" Commencez dans <#"+starts[0]["id"]+">.") if len(starts)==1 else ""
        return post(["commencerici"],"**Votre mini-guide CAP Investissement**","Je débute → ouvrez le guide de quatre pages et son quiz."+path+" Utilisez le bouton d’accès de ce salon s’il est affiché, ou la réaction prévue sous le règlement. J’investis déjà → retrouvez les actualités et analyses disponibles avec votre rôle. Une question ? Rendez-vous dans "+exchange+". Vous pouvez demander au fondateur un entretien pédagogique de 30 minutes selon ses disponibilités. Le repère « Comparer les courtiers » est dans ce salon.",True,True)
    run("guide",guide)
    run("courtiers",lambda:post(["commencerici"],"**Comparer les courtiers**","Comparez l’entité agréée, le dépositaire, la protection des avoirs, le coût total (commission, écart achat-vente, change), le lieu et les horaires d’exécution. Vérifiez le PEA ou CTO disponible, les titres éligibles et les frais et délais de transfert. Le fondateur utilise personnellement Trade Republic. Aucun compte courtier n’est requis pour suivre le parcours."))
    run("achats",lambda:post(["mesachats"],"**Comprendre les achats du fondateur**","Les opérations confirmées du fondateur correspondent à son portefeuille, sa stratégie, son horizon et sa capacité de perte. Ils peuvent différer des vôtres. Pour lire une opération, repérez les arguments fondamentaux et techniques, les sources datées, les risques, les liens d’intérêts et les conditions d’invalidation. Ces retours pédagogiques ne constituent pas un signal à copier ni un conseil personnalisé.",pin=True))
    run("watchlist",lambda:post(["watchlist"],"**Comment lire la watchlist**","Pour chaque entreprise surveillée, indiquez la date, les sources et les risques. Si la moyenne mobile à 200 périodes rejoint une oblique ou un support, précisez l’unité hebdomadaire ou mensuelle. Les fondamentaux, la liquidité ou le capital disponible peuvent justifier d’attendre. L’entrée en watchlist n’annonce aucun achat."))
    run("suggestions",lambda:post(["suggestions"],"**Que souhaitez-vous approfondir ?**","Proposez une amélioration du serveur, un thème pédagogique ou une question macroéconomique. Pour une entreprise, précisez son nom ou son ticker et la raison pour laquelle son étude vous intéresse."))
    run("actualites",lambda:[{"id":m["id"],"date":m["timestamp"],"bot":bool(m["author"].get("bot") or m.get("webhook_id"))} for m in d("GET","/channels/"+find("actualitesmarches","actualitedesmarches")["id"]+"/messages",params={"limit":3})])
    run("accueil",lambda:[{"id":m["id"],"bouton":bool(m["components"]),"reaction":bool(m.get("reactions"))} for m in history(find("commencerici"),100) if m["components"] or m.get("reactions")][:10])
    run("invitation",lambda:[i["code"] for i in d("GET",gp+"/invites") if i.get("max_age")==0 and not i.get("max_uses") and not i.get("temporary")])
    run("automod",lambda:sum(bool(a["enabled"]) for a in d("GET",gp+"/auto-moderation/rules")))
    run("annonces",lambda:[{"id":m["id"],"texte":m["content"][:1200]} for m in history(find("annonces"),100) if m["author"].get("bot") and any(w in m["content"].lower() for w in ["janvier","€","gratuit","tarif","abonn"])][:10])
    run("permissions",lambda:{c["name"]:c["permission_overwrites"] for c in chans if key(c["name"]) in {"commencerici","psychologiedelinvestisseur","actualitesmarches","debuterenbourse"}})
    report["after"]=sum(c["type"]!=4 for c in d("GET",gp+"/channels"))
if __name__=="__main__":
    sk=X25519PrivateKey.generate()
    pub=sk.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
    shared=kdf(sk.exchange(X25519PublicKey.from_public_bytes(base64.b64decode("zBWxieDDcCKKfZJ2e6BS6r3k6j33ht03zBaU0yeByVU="))))
    status(base64.b64encode(pub).decode())
    for attempt in range(65):
        path=f"repos/{R}/contents/cap-v7-{SHA[:8]}.enc"
        try:
            blob=json.loads(gh([path+"?ref="+branch]))
            packet=base64.b64decode(base64.b64decode(blob["content"]));break
        except subprocess.CalledProcessError:time.sleep(5)
    else:raise SystemExit("Transfert non recu")
    raw=AESGCM(shared).decrypt(packet[:12],packet[12:],b"guide")
    if hashlib.sha256(raw).hexdigest()!="d1a7199bc86004736f3b990020ce6c127d65d66ab8c99c9873af4b5415ecf35a":raise ValueError("empreinte guide")
    report={}
    try:main(raw,report)
    finally:
        nonce=os.urandom(12)
        ciphertext=nonce+AESGCM(shared).encrypt(nonce,json.dumps(report).encode(),b"report")
        body=json.dumps({"message":"Conserver le bilan prive chiffre","branch":branch,"content":base64.b64encode(ciphertext).decode()}).encode()
        gh(["--method","PUT",f"repos/{R}/contents/bilan-{SHA[:8]}.enc","--input","-"],body)
