"""Publish the approved journal entry and analysis in their respective channels."""
import hashlib
import json
import os

from setup import API, SetupError, normalized, own_message


def publish():
    api = API(os.environ["DISCORD_BOT_TOKEN"])
    guild = os.environ["DISCORD_GUILD_ID"]
    if normalized(api.call("GET", "/guilds/" + guild)["name"]) != "capinvestissement":
        raise SetupError("Serveur inattendu")
    analyses = os.environ.get("FUNDAMENTAL_ANALYSES")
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
            message = api.call("POST", path, {"embeds": [embed], "allowed_mentions": {"parse": []}, "nonce": marker, "enforce_nonce": True})
        receipt = api.call("GET", path + "/" + message["id"])
        if receipt["channel_id"] != channel["id"] or receipt["embeds"][0]["description"] != article["body"]:
            raise SetupError("Publication à vérifier")
        print("Article confirmé dans", channel["name"], "message", message["id"])
        if analyses is not None:
            print(f"https://discord.com/channels/{guild}/{channel['id']}/{message['id']}")


if __name__ == "__main__":
    publish()
