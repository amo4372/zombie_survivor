# -*- coding: utf-8 -*-
"""v2.10.7 双进程联机验证 · 主机侧（真实 socket，独立进程）"""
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

PORT = 47891
OUT = "/tmp/net7_host.json"
st = {"role": "host", "events": []}

g = Game()
g.config.control_mode = ControlMode.KEYBOARD
g.config.game_mode = GameMode.TIMED
g.net_cfg.update({"room_name": "v2107p", "port": PORT, "password": "",
                  "player_name": "房主", "teams": 2, "map": 0, "mode": "timed"})
st["room"] = bool(g.net_create_room())
json.dump(st, open(OUT, "w"))

start = time.time()
marked = set()
while time.time() - start < 40:
    g.update(1 / 60.0)
    srv = getattr(g, "net_server", None)
    if srv and "started" not in marked:
        others = [p for p in srv.players.values() if not p.get("host")]
        if others and all(p.get("ready") for p in others):
            g.net_host_start(); marked.add("started"); st["events"].append("start")
            json.dump(st, open(OUT, "w"))
    if g.state == GameState.PLAYING and "playing" not in marked:
        g.net_confirm_loadout("突击步枪", "突击手")
        marked.add("playing"); st["events"].append("playing")
        json.dump(st, open(OUT, "w"))
    if g.state == GameState.PLAYING and "armed" not in marked:
        for pid, pl in list(g.net_player_map.items()):
            if int(pid) == 0:
                continue
            pl.skill_tree.skill_points = 1
            pl.skill_cards = pl.skill_tree.get_random_skill_cards(3)
            pl.pending_level_up = True
            pl.pending_levels = 1
            st["skill"] = list(pl.skill_cards)[0].name
            st["pid"] = int(pid)
            _sty = list(pl.skill_cards)[0].skill_type
            pl._v2107_stype = _sty
            st["stype"] = getattr(_sty, "name", str(_sty))
            st["lv0"] = pl.skill_tree.get_skill(_sty).current_level
        marked.add("armed"); json.dump(st, open(OUT, "w"))
    _remote = (g.net_player_map or {}).get(int(st.get("pid", 1)))
    if _remote is not None:
        _lv_now = _remote.skill_tree.get_skill(_remote._v2107_stype).current_level
        if "armed" in marked and _lv_now > int(st.get("lv0", -1)):
            st["lv1"] = _lv_now; st["events"].append("applied"); json.dump(st, open(OUT, "w")); break
    if g.net_upgrade_offers and "offer" not in marked:
        marked.add("offer"); st["events"].append("offer")
        st["offers"] = sorted(int(k) for k in g.net_upgrade_offers)
        st["cards"] = len(g.net_upgrade_offers[list(g.net_upgrade_offers)[0]]["cards"])
        json.dump(st, open(OUT, "w"))
    time.sleep(1 / 90.0)
st["done"] = True
st["offers_left"] = sorted(int(k) for k in (g.net_upgrade_offers or {}))
try:
    g.renderer.render()
    st["render"] = True
except Exception as e:
    st["render"] = repr(e)
json.dump(st, open(OUT, "w"))
print("HOST:", json.dumps(st, ensure_ascii=False))
