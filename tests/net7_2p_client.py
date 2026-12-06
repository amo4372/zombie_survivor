# -*- coding: utf-8 -*-
"""v2.10.7 双进程联机验证 · 客户端侧（真实 socket，独立进程）"""
import os, sys, time, json
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
sys.path.insert(0, os.path.join(ROOT, "_vendor"))
os.environ["SDL_VIDEODRIVER"] = "dummy"; os.environ["SDL_AUDIODRIVER"] = "dummy"
import pygame; pygame.init(); pygame.display.set_mode((960, 540))
try:
    import updater; updater.verify_assets = lambda: ([], [], "ok")
except Exception:
    pass
from config import GameState, GameMode, ControlMode
from zombie_pkg import Game
from net import GameClient

PORT = 47891
OUT = "/tmp/net7_client.json"
HOSTF = "/tmp/net7_host.json"
while not os.path.exists(HOSTF):
    time.sleep(0.1)
while True:
    try:
        if json.load(open(HOSTF)).get("room"):
            break
    except Exception:
        pass
    time.sleep(0.1)

st = {"role": "client", "events": []}
c = Game()
c.config.control_mode = ControlMode.KEYBOARD
c.config.game_mode = GameMode.TIMED
cl = GameClient("127.0.0.1", PORT, name="小明", password="")
st["connected"] = bool(cl.connect_now())
c.net_client = cl; c.net_role = "client"; c.net_you = cl.you
c.net_lobby = cl.lobby or {}; c.state = GameState.NET_LOBBY
json.dump(st, open(OUT, "w"))

start = time.time()
marked = set()
while time.time() - start < 40:
    if "ready" not in marked and len((c.net_lobby or {}).get("players") or []) >= 2:
        cl.send({"cmd": "ready", "ready": True}); marked.add("ready")
        st["events"].append("ready"); json.dump(st, open(OUT, "w"))
    if "loadout" not in marked and getattr(c, "state", None) in (GameState.NET_LOADOUT, GameState.PLAY_SELECT):
        cl.send({"cmd": "loadout", "weapon": "霰弹枪", "character": "医护兵",
                 "weapon_level": 1, "char_level": 1})
        marked.add("loadout"); st["events"].append("loadout"); json.dump(st, open(OUT, "w"))
    c.update(1 / 60.0)
    if c.state == GameState.PLAYING and "playing" not in marked:
        marked.add("playing"); st["events"].append("playing")
        json.dump(st, open(OUT, "w"))
    if getattr(c, "net_upgrade_offer", None) and "offer" not in marked:
        marked.add("offer"); st["events"].append("offer")
        sel, cards, remain = c._net_upgrade_local_state()
        st["cards"] = len(cards); st["visible"] = bool(sel and getattr(sel, "visible", False))
        st["names"] = [k.name for k in cards]; st["remain"] = round(float(remain), 1)
        try:
            c.renderer.render(); st["render"] = True
        except Exception as e:
            st["render"] = repr(e)
        json.dump(st, open(OUT, "w"))
        c.net_upgrade_pick(0)
    if "offer" in marked and not getattr(c, "net_upgrade_offer", None) and "closed" not in marked:
        marked.add("closed"); st["events"].append("closed")
        json.dump(st, open(OUT, "w")); break
    time.sleep(1 / 90.0)
st["done"] = True
json.dump(st, open(OUT, "w"))
print("CLIENT:", json.dumps(st, ensure_ascii=False))
