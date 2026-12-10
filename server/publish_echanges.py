"""Publish one private editorial package to the CAP exchanges channel."""
import hashlib
import io
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import requests

from setup import API, SetupError, match, normalized, own_message


def render(sheet):
    cards = sheet["cards"]
    rows = (len(cards) + 1) // 2
    fig = plt.figure(figsize=(14, 1.5 + 2.45 * rows), facecolor="#f5f5ee")
    fig.text(.035, .975, sheet["title"], va="top", fontsize=23, weight="bold", color="#174b42")
    fig.text(.035, .932, sheet["subtitle"], va="top", fontsize=11)
    grid = fig.add_gridspec(rows, 2, left=.025, right=.985, bottom=.045, top=.87, wspace=.06, hspace=.17)
    for i, card in enumerate(cards):
        panel = fig.add_subplot(grid[i // 2, i % 2])
        panel.set(xticks=[], yticks=[], xlim=(0, 1), ylim=(0, 1))
        for spine in panel.spines.values():
            spine.set_color("#d3ded7")
        panel.text(.025, .94, card[0], va="top", fontsize=14, weight="bold", color="#174b42")
        panel.text(.025, .79, card[1], va="top", fontsize=9)
        data = card[2]
        palette = ["#147760", "#557e99", "#ce9458", "#947a9a", "#a9bb95", "#bea56f"]
        ax = panel.inset_axes([.01, .05, .27, .61])
        ax.pie([v[1] for v in data], colors=palette, startangle=90, counterclock=False,
               wedgeprops={"width": .36, "edgecolor": "white"})
        for j, (name, value, change) in enumerate(data):
            y = .64 - j * min(.132, .56 / max(1, len(data)-1))
            panel.text(.30, y, "●", color=palette[j], fontsize=11)
            panel.text(.345, y, name, fontsize=10)
            panel.text(.81, y, f"{value:g} %".replace(".", ","), ha="right", fontsize=10)
            panel.text(.975, y, change, ha="right", fontsize=10)
    out = io.BytesIO()
    fig.savefig(out, format="png", dpi=150)
    plt.close(fig)
    return out.getvalue()


def run():
    data = json.loads(os.environ["CAP_EXCHANGES_PACKAGE"])
    token = os.environ["DISCORD_BOT_TOKEN"]
    guild = os.environ["DISCORD_GUILD_ID"]
    api = API(token)
    if normalized(api.call("GET", "/guilds/" + guild)["name"]) != "capinvestissement":
        raise SetupError("Serveur inattendu")
    channel = match(api.call("GET", "/guilds/" + guild + "/channels"), {"name": "échanges", "type": 0})
    if not channel:
        raise SetupError("Salon Échanges introuvable")
    cid = channel["id"]
    title, body = data["title"], data["body"]
    if not (0 < len(title) <= 256 and 0 < len(body) <= 4096 and len(data["sheets"]) == 2):
        raise SetupError("Format des articles ou visuels invalide")
    marker = hashlib.sha256(("echanges/" + title).encode()).hexdigest()[:20]
    path = "/channels/" + cid + "/messages"
    bot = api.call("GET", "/users/@me")["id"]
    msg = own_message(api, cid, bot, (marker,))
    files = [(f"CAP_{i+1}.png", render(sheet)) for i, sheet in enumerate(data["sheets"])]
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
