"""Publish one private editorial package to the CAP exchanges channel."""
import hashlib
import base64
import hmac
import json
import os
import re
import zlib

import requests
from nacl.public import PrivateKey, SealedBox

from setup import API, SetupError, match, normalized, own_message


def git_blob(sha):
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise SetupError("Référence de fichier invalide")
    repo = os.environ["GITHUB_REPOSITORY"]
    resp = requests.get(f"https://api.github.com/repos/{repo}/git/blobs/{sha}",
                        headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"]}, timeout=30)
    resp.raise_for_status()
    return base64.b64decode(resp.json()["content"])


def run():
    token = os.environ["DISCORD_BOT_TOKEN"]
    # Domain-separated key for this repository and destination only.
    key = PrivateKey(hmac.digest(token.encode(), b"cap-investissement/echanges/sealedbox/v1", "sha256"))
    ref = os.environ.get("PACKAGE_REF", "")
    if not ref:
        print("Clé publique de transmission :", bytes(key.public_key).hex())
        return
    chunks = json.loads(git_blob(ref))
    if not isinstance(chunks, list) or not 1 <= len(chunks) <= 64:
        raise SetupError("Manifeste invalide")
    data = json.loads(zlib.decompress(SealedBox(key).decrypt(b"".join(git_blob(s) for s in chunks))))
    guild = os.environ["DISCORD_GUILD_ID"]
    api = API(token)
    if normalized(api.call("GET", "/guilds/" + guild)["name"]) != "capinvestissement":
        raise SetupError("Serveur inattendu")
    channel = match(api.call("GET", "/guilds/" + guild + "/channels"), {"name": "échanges", "type": 0})
    if not channel:
        raise SetupError("Salon Échanges introuvable")
    cid = channel["id"]
    title, body = data["title"], data["body"]
    if not (0 < len(title) <= 256 and 0 < len(body) <= 4096 and len(data["images"]) == 2):
        raise SetupError("Format des articles ou visuels invalide")
    marker = hashlib.sha256(("echanges/" + title).encode()).hexdigest()[:20]
    path = "/channels/" + cid + "/messages"
    bot = api.call("GET", "/users/@me")["id"]
    msg = own_message(api, cid, bot, (marker,))
    files = [(f"CAP_{i+1}.png", base64.b64decode(image, validate=True)) for i, image in enumerate(data["images"])]
    if any(not raw.startswith(b"\x89PNG\r\n\x1a\n") for _, raw in files):
        raise SetupError("Pièce jointe PNG invalide")
    if not msg:
        payload = {"embeds": [{"title": title, "description": body, "color": 0x187660, "footer": {"text": marker}}],
                   "allowed_mentions": {"parse": []}, "nonce": marker, "enforce_nonce": True,
                   "attachments": [{"id": i, "filename": name} for i, (name, _) in enumerate(files)]}
        response = requests.post("https://discord.com/api/v10" + path, headers={"Authorization": "Bot " + token},
                                 data={"payload_json": json.dumps(payload)}, timeout=40, allow_redirects=False,
                                 files={f"files[{i}]": (name, raw, "image/png") for i, (name, raw) in enumerate(files)})
        if not response.ok:
            raise SetupError(f"Envoi Discord HTTP {response.status_code}")
        msg = response.json()
    receipt = api.call("GET", path + "/" + msg["id"])
    embed = receipt["embeds"][0]
    if (receipt["channel_id"] != cid or receipt["author"]["id"] != bot or embed["description"] != body
            or embed["title"] != title or [(a["filename"], a["size"]) for a in receipt["attachments"]]
            != [(name, len(raw)) for name, raw in files]):
        raise SetupError("Relecture du message ou des pièces jointes à vérifier")
    print("Publication vérifiée, deux images. Salon", cid, "message", msg["id"])


if __name__ == "__main__":
    run()
