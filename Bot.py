import discord
from discord import app_commands
from discord.ext import commands
from pyccapi import CCAPI, CCAPI_PAD
from ftplib import FTP
import aiohttp
import os
import asyncio
import time

TOKEN = "YOUR_DISCORD_BOT_TOKEN"
PKG_DIR = "./pkgs"

os.makedirs(PKG_DIR, exist_ok=True)

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)
tree = bot.tree

sessions = {}
active_ps3 = {}

def get_ps3(user_id):
    name = active_ps3.get(user_id)
    if not name:
        return None
    return sessions[user_id][name]

async def webman(ip, cmd):
    async with aiohttp.ClientSession() as s:
        await s.get(f"http://{ip}/{cmd}")

def press(cc, button, delay=0.15):
    cc.set_pad_button(CCAPI_PAD.PAD_0, button, True)
    time.sleep(delay)
    cc.set_pad_button(CCAPI_PAD.PAD_0, button, False)

@tree.command(name="ps3add")
async def ps3add(interaction, name: str, ip: str):
    ps3 = CCAPI(ip)
    ps3.connect()
    sessions.setdefault(interaction.user.id, {})[name] = {"ip": ip, "ccapi": ps3}
    active_ps3[interaction.user.id] = name
    await interaction.response.send_message(f"Added {name}")

@tree.command(name="ps3use")
async def ps3use(interaction, name: str):
    if name not in sessions.get(interaction.user.id, {}):
        return await interaction.response.send_message("Not found")
    active_ps3[interaction.user.id] = name
    await interaction.response.send_message(f"Using {name}")

@tree.command(name="ps3list")
async def ps3list(interaction):
    await interaction.response.send_message("\n".join(sessions.get(interaction.user.id, {}).keys()) or "None")

@tree.command(name="pkgs")
async def pkgs(interaction):
    await interaction.response.send_message("\n".join(f for f in os.listdir(PKG_DIR) if f.endswith(".pkg")) or "None")

@tree.command(name="installpkg")
async def installpkg(interaction, filename: str):
    ps3 = get_ps3(interaction.user.id)
    if not ps3:
        return await interaction.response.send_message("No PS3")
    path = os.path.join(PKG_DIR, filename)
    if not os.path.exists(path):
        return await interaction.response.send_message("Missing PKG")
    ip = ps3["ip"]
    msg = await interaction.response.send_message("Uploading 0%")
    size = os.path.getsize(path)
    sent = 0
    def cb(data):
        nonlocal sent
        sent += len(data)
        pct = int(sent / size * 100)
        asyncio.run_coroutine_threadsafe(msg.edit(content=f"Uploading {pct}%"), bot.loop)
    ftp = FTP(ip)
    ftp.login()
    ftp.cwd("/dev_hdd0/packages")
    with open(path, "rb") as f:
        ftp.storbinary(f"STOR {filename}", f, 8192, cb)
    ftp.quit()
    await msg.edit(content="Uploaded")
    await webman(ip, "refresh.ps3")
    ps3["ccapi"].notify("Install PKG from Package Manager")
    await asyncio.sleep(5)
    ftp = FTP(ip)
    ftp.login()
    ftp.delete(f"/dev_hdd0/packages/{filename}")
    ftp.quit()
    await msg.edit(content="Done")

@tree.command(name="ps3term")
async def ps3term(interaction, command: str):
    ps3 = get_ps3(interaction.user.id)
    if not ps3:
        return await interaction.response.send_message("No PS3")
    cc = ps3["ccapi"]
    if command == "reboot":
        cc.reboot()
    elif command == "shutdown":
        cc.shutdown()
    elif command == "temp":
        return await interaction.response.send_message(f"{cc.get_temperature('CELL')}C {cc.get_temperature('RSX')}C")
    else:
        cc.notify(command)
    await interaction.response.send_message("OK")

@tree.command(name="fan")
async def fan(interaction, value: str):
    ps3 = get_ps3(interaction.user.id)
    if not ps3:
        return await interaction.response.send_message("No PS3")
    if value == "auto":
        await webman(ps3["ip"], "cpursx.ps3?fan=auto")
    else:
        await webman(ps3["ip"], f"cpursx.ps3?fan={value}")
    await interaction.response.send_message("OK")

@tree.command(name="ps3control")
async def ps3control(interaction, action: str):
    ps3 = get_ps3(interaction.user.id)
    if not ps3:
        return await interaction.response.send_message("No PS3")
    cc = ps3["ccapi"]
    m = {
        "left": CCAPI_PAD.LEFT,
        "right": CCAPI_PAD.RIGHT,
        "up": CCAPI_PAD.UP,
        "down": CCAPI_PAD.DOWN,
        "ok": CCAPI_PAD.CROSS,
        "back": CCAPI_PAD.CIRCLE,
        "start": CCAPI_PAD.START,
        "ps": CCAPI_PAD.PS
    }
    if action not in m:
        return await interaction.response.send_message("Invalid")
    press(cc, m[action])
    await interaction.response.send_message(action)

@bot.event
async def on_ready():
    await tree.sync()
    print("Ready")

bot.run(TOKEN)
