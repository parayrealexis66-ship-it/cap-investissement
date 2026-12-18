"""Publish the approved journal entry and analysis in their respective channels."""
import base64
import hashlib
import hmac
import zlib
import json
import os

from setup import API, SetupError, match, normalized, own_message


def illustrated_package(ref, names):
    from publish_echanges import PrivateKey, SealedBox, git_blob

    chunks = json.loads(git_blob(ref))
    if not isinstance(chunks, list) or not 1 <= len(chunks) <= 64:
        raise SetupError("Manifeste invalide")
    token = os.environ["DISCORD_BOT_TOKEN"]
    key = PrivateKey(hmac.digest(token.encode(), b"cap-investissement/echanges/sealedbox/v1", "sha256"))
    ciphertext = b"".join(git_blob(chunk) for chunk in chunks)
    package = json.loads(zlib.decompress(SealedBox(key).decrypt(ciphertext)))
    if names == ("Journalier.webp",) and package.get("monthly") is True:
        count = len(package["images"])
        if count not in (1, 2):
            raise SetupError("Un ou deux graphiques mensuels attendus")
        names = tuple(f"Mensuel-{i+1}.webp" for i in range(count))
    charts = []
    for name, encoded in zip(names, package["images"], strict=True):
        image = base64.b64decode(encoded, validate=True)
        if image[:4] != b"RIFF" or image[8:12] != b"WEBP":
            raise SetupError("Graphique WebP invalide")
        charts.append((name, image))
    return package["articles"], charts


def send_charts(path, payload, charts):
    import requests

    payload["attachments"] = [{"id": i, "filename": name} for i, (name, _) in enumerate(charts)]
    response = requests.post(
        "https://discord.com/api/v10" + path,
        headers={"Authorization": "Bot " + os.environ["DISCORD_BOT_TOKEN"]},
        data={"payload_json": json.dumps(payload)},
        files={f"files[{i}]": (name, data, "image/webp") for i, (name, data) in enumerate(charts)},
        timeout=40, allow_redirects=False,
    )
    if response.status_code != 200:
        raise SetupError(f"Envoi Discord HTTP {response.status_code}")
    return response.json()


def publish_watchlist():
    api = API(os.environ["DISCORD_BOT_TOKEN"])
    guild = os.environ["DISCORD_GUILD_ID"]
    if normalized(api.call("GET", "/guilds/" + guild)["name"]) != "capinvestissement":
        raise SetupError("Serveur inattendu")
    channels = api.call("GET", "/guilds/" + guild + "/channels")
    channel = match(channels, {"type": 0, "name": "watchlist"})
    if not channel:
        raise SetupError("Watchlist introuvable")

    articles, charts = illustrated_package(os.environ["WATCHLIST_REF"], ("Journalier.webp",))
    article, = articles
    title, body = article["title"], article["body"]
    if not (0 < len(title) <= 256 and 0 < len(body) <= 4096):
        raise SetupError("Article invalide")
    marker = hashlib.sha256(title.encode()).hexdigest()[:20]
    bot_id = api.call("GET", "/users/@me")["id"]
    cid = channel["id"]
    path = "/channels/" + cid + "/messages"
    message = own_message(api, cid, bot_id, (marker,))
    if not message:
        recent = api.call("GET", path + "?limit=100")
        for item in recent:
            if title in item.get("content", "") or any(e.get("title") == title for e in item.get("embeds", [])):
                message = item
                break
    if not message:
        embed = {"title": title, "description": body, "color": 0x287557, "footer": {"text": marker}}
        payload = {"embeds": [embed], "allowed_mentions": {"parse": []}, "nonce": marker, "enforce_nonce": True}
        message = send_charts(path, payload, charts)

    receipt = api.call("GET", path + "/" + message["id"])
    files = [(a["filename"], a["size"]) for a in receipt["attachments"]]
    if (receipt["channel_id"] != cid or receipt["author"]["id"] != bot_id
            or not receipt["embeds"] or receipt["embeds"][0].get("title") != title
            or receipt["embeds"][0].get("description") != body
            or files != [(name, len(data)) for name, data in charts]):
        raise SetupError("Vérifier le message existant et sa pièce jointe")
    print("Watchlist : texte et graphiques vérifiés", cid, message["id"], len(files))


def publish():
    api = API(os.environ["DISCORD_BOT_TOKEN"])
    guild = os.environ["DISCORD_GUILD_ID"]
    if normalized(api.call("GET", "/guilds/" + guild)["name"]) != "capinvestissement":
        raise SetupError("Serveur inattendu")
    analyses = os.environ.get("FUNDAMENTAL_ANALYSES")
    charts = []
    if os.environ.get("PAIR_REF") and analyses is None:
        articles, charts = illustrated_package(os.environ["PAIR_REF"], ("Journalier.webp", "Mensuel.webp"))
    else:
        articles = json.loads(analyses if analyses is not None else os.environ["EDITORIAL_PAIR"])
    if len(articles) != 2 or any(not (0 < len(a["body"]) <= 4096 and 0 < len(a["title"]) <= 256) for a in articles):
        raise SetupError("Format éditorial invalide")
    channels = api.call("GET", "/guilds/" + guild + "/channels")
    # Match the two verified CAP text channels even after a rename.
    fingerprints = {
        "mes-achats": "264a990aaa966c417619576e5ea1c1e6dd832003b54e2bf5e1d69b81f9004cda",
        "analyses-entreprises": "610cc40cc9b8b5ead837c0c528fd2d1569af5a6e600f3ff59bfc4c826a50259a",
    }

    def resolve(name, aliases):
        matches = [c for c in channels if c["type"] == 0 and
                   hashlib.sha256(c["id"].encode()).hexdigest() == fingerprints[name]]
        if len(matches) != 1 or normalized(matches[0]["name"]) not in {
            normalized(label) for label in (name, *aliases)
        }:
            raise SetupError("Salon absent ou renommé hors liste : " + name)
        return matches[0]

    analysis = resolve("analyses-entreprises", (
        "analyses-des-entreprises", "fondamentaux-des-entreprises",
        "analyse-fondamentale", "analyses-fondamentales", "analyse-entreprises",
    ))
    journal = analysis if analyses is not None else resolve("mes-achats", ("mes-achats-actions",))
    targets = (journal, analysis)
    bot = api.call("GET", "/users/@me")
    for channel, article in zip(targets, articles):
        marker = hashlib.sha256(article["title"].encode()).hexdigest()[:20]
        path = "/channels/" + channel["id"] + "/messages"
        message = own_message(api, channel["id"], bot["id"], (marker,))
        if not message:
            embed = {"title": article["title"], "description": article["body"], "color": 0x287557, "footer": {"text": marker}}
            payload = {"embeds": [embed], "allowed_mentions": {"parse": []}, "nonce": marker, "enforce_nonce": True}
            message = send_charts(path, payload, charts) if charts else api.call("POST", path, payload)
        receipt = api.call("GET", path + "/" + message["id"])
        if receipt["channel_id"] != channel["id"] or receipt["embeds"][0]["description"] != article["body"]:
            raise SetupError("Publication à vérifier")
        if charts:
            actual = sorted((a["filename"], a["size"]) for a in receipt["attachments"])
            expected = sorted((name, len(data)) for name, data in charts)
            if actual != expected or receipt["author"]["id"] != bot["id"] or receipt["embeds"][0]["title"] != article["title"]:
                raise SetupError("Relecture des graphiques ou du titre à vérifier")
            print("Texte et deux graphiques vérifiés", channel["id"], message["id"])
            continue
        print("Article confirmé dans", channel["name"], "message", message["id"])
        if analyses is not None:
            print(f"https://discord.com/channels/{guild}/{channel['id']}/{message['id']}")


if __name__ == "__main__":
    publish()
