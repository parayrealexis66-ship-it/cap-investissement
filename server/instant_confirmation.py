"""Run with discord.py >=2.4,<3 on a continuous host using the existing bot secrets."""
import re
import logging
import os

import discord

from member_access import ACCEPTED, READ_ONLY_RULES, RULES, discovery_active, key

GUILD_ID = int(os.environ["GUILD"])
log = logging.getLogger(__name__)


def unique_named(items, name):
    matches = [item for item in items if key(item.name) == key(name)]
    if len(matches) != 1:
        raise RuntimeError("Configuration du rôle ou du salon ambiguë")
    return matches[0]


class Confirmation(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="J’ai lu et j’accepte", style=discord.ButtonStyle.success,
                       custom_id="cap:rules:accept:v1")
    async def accept(self, interaction, button):
        await interaction.response.defer(ephemeral=True, thinking=True)
        guild = interaction.guild
        if not guild or guild.id != GUILD_ID or interaction.channel_id != interaction.client.welcome_id:
            await interaction.followup.send("Utilise le bouton dans Commencer ici.", ephemeral=True)
            return
        if interaction.message.id != interaction.client.rules_id:
            await interaction.followup.send("Utilise le bouton du règlement actuel.", ephemeral=True)
            return
        try:
            discovery = await interaction.client.confirm_member(interaction.user)
        except (discord.HTTPException, RuntimeError):
            await interaction.followup.send("Validation indisponible. Ajoute la réaction ✅ sous le règlement.", ephemeral=True)
            return
        text = ("Bienvenue ! Ton accès découverte, y compris les espaces abonnés, est ouvert."
                if discovery else "Bienvenue ! Ton espace gratuit est ouvert.")
        await interaction.followup.send(text + " Tu peux rejoindre Échanges.", ephemeral=True)


class Client(discord.Client):
    welcome_id = None
    rules_id = None

    async def confirm_member(self, member):
        discovery = discovery_active(member.guild.id)
        roles = await member.guild.fetch_roles()
        names = ("Membre confirmé", "Abonné") if discovery else ("Membre confirmé",)
        required = [unique_named(roles, name) for name in names]
        if any(role.managed or role.permissions.value for role in required):
            raise RuntimeError("Rôle incompatible")
        if missing := [role for role in required if role not in member.roles]:
            await member.add_roles(*missing, reason="Règlement accepté dans Commencer ici")
        return discovery

    async def on_raw_reaction_add(self, event):
        if (event.guild_id == GUILD_ID and event.message_id == self.rules_id
                and str(event.emoji) == "✅" and event.member and not event.member.bot):
            await self.confirm_member(event.member)

    async def on_message(self, message):
        if (message.channel.id != self.welcome_id or message.author.bot
                or message.type not in (discord.MessageType.default, discord.MessageType.reply)):
            return
        answer = re.sub(r"<@!?" + str(self.user.id) + r">", "", message.content)
        if key(answer) in ACCEPTED:
            await self.confirm_member(message.author)
        elif (message.content and message.author.id != message.guild.owner_id
                and not message.author.guild_permissions.manage_messages
                and message.channel.permissions_for(message.guild.me).manage_messages):
            await message.delete()

    async def setup_hook(self):
        self.add_view(Confirmation())
        self.billing = None
        if os.environ.get("STRIPE_SECRET_KEY"):
            from billing_discord import Billing
            self.billing = Billing(self, GUILD_ID)
            self.add_view(self.billing)

    async def on_ready(self):
        guild = self.get_guild(GUILD_ID)
        if guild is None:
            raise RuntimeError("Serveur configuré indisponible")
        channel = unique_named(guild.text_channels, "commencer ici")
        async for message in channel.history(limit=None):
            if message.author.id == self.user.id and message.content in (READ_ONLY_RULES, RULES):
                self.welcome_id = channel.id
                self.rules_id = message.id
                await message.edit(view=Confirmation())
                log.info("Bouton de confirmation disponible")
                if self.billing:
                    await self.billing.start(guild)
                return
        raise RuntimeError("Règlement introuvable")


if __name__ == "__main__":
    client = Client(intents=discord.Intents(guilds=True, guild_messages=True, guild_reactions=True, message_content=True))
    client.run(os.environ["BOT_TOKEN"])
