"""Apply the CAP welcome migration and publish the approved preview announcement."""
from member_access import BASE, GUILD, HISTORY, SEND, THREADS, VIEW, RULES, api, key, recent, role, single

READ_ONLY_RULES = RULES[:RULES.index("Pour ouvrir Échanges")] + "Pour ouvrir Échanges, clique sur **J’ai lu et j’accepte** si le bouton est affiché. Sinon, ajoute la réaction ✅ sous ce règlement. Le bot traite aussi les réactions lors de ses vérifications automatiques."
WRITE = SEND | THREADS
ARCHIVE = "archive-commencer-ici"
STAGING = "preparation-commencer-ici"
MARKER = "**Cap Investissement est en accès découverte jusqu’au 31 décembre 2026 inclus.**"


def overwrites(bot, access, denied, extra=()):
    return [
        {"id": GUILD, "type": 0, "allow": str(access), "deny": str(denied)},
        {"id": bot, "type": 1, "allow": str(VIEW | HISTORY | SEND), "deny": "0"},
        *extra,
    ]


def named(channels, name):
    return [c for c in channels if key(c["name"]) == key(name)]


def path(channel):
    return "/channels/" + channel["id"]


def forum_channel(channels, bot, paid):
    analysis = single([c for c in channels if key(c["name"]) in {"analysesentreprises", "analyseentreprise"}])
    permissions = overwrites(bot, 0, VIEW | WRITE, [
        {"id": paid, "type": 0, "allow": str(VIEW | HISTORY), "deny": str(WRITE)}
    ])
    matches = named(channels, "watchlist")
    if matches:
        channel = single(matches)
    else:
        channel = api("POST", BASE + "/channels", {
            "name": "watchlist", "type": 0, "parent_id": analysis.get("parent_id"),
            "topic": "Actions surveillées, graphiques annotés et points de suivi.",
            "permission_overwrites": permissions,
        })
    check_overwrites(path(channel), permissions)
    print("Watchlist vérifiée : espace abonné, publication réservée à l’équipe")
    print(f"Watchlist : https://discord.com/channels/{GUILD}/{channel['id']}")
    return channel


def check_overwrites(route, expected):
    actual = api("GET", route)["permission_overwrites"]
    def records(rows):
        return {p["id"]: (p["type"], int(p["allow"]), int(p["deny"])) for p in rows}
    if records(actual) != records(expected):
        raise RuntimeError("Droits Discord différents de la configuration attendue")


def announce(channels, watchlist, bot):
    channel = single(named(channels, "annonces"))
    route = path(channel) + "/messages"
    content = (
        "📌 " + MARKER + "\n\n"
        "D’ici là, vous pouvez découvrir les analyses d’entreprises, les graphiques et "
        f"<#{watchlist['id']}>, où je partagerai les actions que je surveille, les zones "
        "de prix que j’observe et ce qui pourrait me faire revoir mon analyse.\n\n"
        "À partir du **1er janvier 2027**, Échanges restera accessible gratuitement aux "
        "membres confirmés. Les analyses et la Watchlist feront partie de l’espace Premium. "
        "Le lien Stripe sera publié ici pour celles et ceux qui souhaitent s’abonner."
    )
    prior = [m for m in recent(route) if MARKER in m.get("content", "")]
    if prior:
        msg = single(prior)
        if msg["content"] != content:
            raise RuntimeError("Une annonce similaire existe déjà avec un autre contenu")
    else:
        msg = api("POST", route, {"content": content, "allowed_mentions": {"parse": []}})
    if not msg["pinned"]:
        api("PUT", route + "/pins/" + msg["id"])
    verified = api("GET", route + "/" + msg["id"])
    if not verified["pinned"] or verified["content"] != content or verified["author"]["id"] != bot:
        raise RuntimeError("Annonce épinglée non vérifiée")
    print(f"Annonce épinglée : https://discord.com/channels/{GUILD}/{channel['id']}/{msg['id']}")


def welcome(channels, bot):
    old = single(named(channels, "commencer-ici"))
    old_path = path(old)
    shown = list(recent(old_path + "/messages"))
    archive_perms = overwrites(bot, 0, VIEW | WRITE)
    final_perms = overwrites(bot, VIEW | HISTORY, WRITE)
    if len(shown) == 1 and shown[0]["author"]["id"] == bot and shown[0]["content"] == READ_ONLY_RULES:
        current = old
    else:
        if named(channels, ARCHIVE):
            raise RuntimeError("Une archive existe déjà pour ce salon")
        staging = named(channels, STAGING)
        current = single(staging) if staging else api("POST", BASE + "/channels", {
            "name": STAGING, "type": 0, "parent_id": old.get("parent_id"),
            "position": old["position"],
            "topic": "Lis le règlement puis valide-le pour ouvrir Échanges.",
            "permission_overwrites": archive_perms,
        })
        new_path = path(current)
        check_overwrites(new_path, archive_perms)
        messages = list(recent(new_path + "/messages"))
        if messages:
            rules = single(messages)
            if rules["author"]["id"] != bot or rules["content"] != READ_ONLY_RULES:
                raise RuntimeError("Message inattendu dans le nouvel accueil")
        else:
            rules = api("POST", new_path + "/messages", {
                "content": READ_ONLY_RULES, "allowed_mentions": {"parse": []},
            })
        reaction = new_path + "/messages/" + rules["id"] + "/reactions/%E2%9C%85/@me"
        api("PUT", reaction)
        api("PATCH", old_path, {"name": ARCHIVE, "permission_overwrites": archive_perms})
        try:
            check_overwrites(old_path, archive_perms)
            api("PATCH", new_path, {"name": old["name"], "permission_overwrites": final_perms})
            check_overwrites(new_path, final_perms)
        except Exception:
            api("PATCH", new_path, {"name": STAGING, "permission_overwrites": archive_perms})
            api("PATCH", old_path, {
                "name": old["name"], "permission_overwrites": old["permission_overwrites"],
            })
            raise
        if len(list(recent(old_path + "/messages"))) != len(shown):
            raise RuntimeError("Nombre de messages archivés différent du relevé initial")
        print(f"Archive privée vérifiée : {len(shown)} messages conservés")

    route = path(current)
    check_overwrites(route, final_perms)
    msg = single(list(recent(route + "/messages")))
    if msg["author"]["id"] != bot or msg["content"] != READ_ONLY_RULES:
        raise RuntimeError("Le nouveau salon contient un message inattendu")
    reaction = any(r["emoji"]["name"] == "✅" and r["me"] for r in msg.get("reactions", []))
    if not reaction:
        raise RuntimeError("Réaction de validation manquante")
    button = any(b.get("custom_id") == "cap:rules:accept:v1" and not b.get("disabled")
                 for row in msg.get("components", []) for b in row.get("components", []))
    print(f"Accueil en lecture seule vérifié : 1 message du bot, réaction={reaction}, bouton={button}")
    print(f"Accueil : https://discord.com/channels/{GUILD}/{current['id']}/{msg['id']}")


if __name__ == "__main__":
    channels = api("GET", BASE + "/channels")
    bot = api("GET", "/users/@me")["id"]
    paid = role("Abonné", api("GET", BASE + "/roles"), False)
    failures = []
    watchlist = None
    for label, action in (
        ("watchlist", lambda: forum_channel(channels, bot, paid)),
        ("annonce", lambda: announce(channels, watchlist, bot) if watchlist else None),
        ("accueil", lambda: welcome(channels, bot)),
    ):
        try:
            result = action()
            if label == "watchlist":
                watchlist = result
        except RuntimeError as err:
            failures.append(label)
            print(f"Échec {label} : {err}")
    if failures:
        raise SystemExit(1)
