# -*- coding: utf-8 -*-
"""v2.20.0 冒烟测试

覆盖本轮六件事：
1) Mod 接口：HUD 数据板 / 数据总线 / 本地数据桥（心率 mod 的取数通道）
2) 联机房客端渲染补齐：草丛、掉落道具、经验球、子弹、技能预警、黑洞/区域
3) 同屏双人 P2 的 冰霜新星 / 黑洞 / 连锁闪电 / 幻影打击 对敌阵营玩家生效
4) 核弹/辐射/烟雾大 Surface 缓存（不再每帧新建）
5) 黑洞改版：引力小球飞行 → 碰实体/射程极限炸开 → 生成黑洞
6) 自动更新直连优先（不再无条件套 gh-proxy）
"""
import math
import os
import sys
import json
import time
import urllib.request

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pygame

pygame.init()
pygame.display.set_mode((1280, 720))

from config import GameState, ControlMode, EnemyType, SkillType
from game import Game
from skills import Skill
from entities_pkg.enemy import Enemy
import mod_loader

PASS = 0
FAIL = 0


def check(name, cond=True, extra=""):
    global PASS, FAIL
    if not isinstance(name, str):
        name, cond = cond, bool(name)
    if cond:
        PASS += 1
        print(f"  ok  {name}")
    else:
        FAIL += 1
        print(f"  FAIL {name} {extra}")


def new_game(pvp=False):
    g = Game()
    g.config.control_mode = ControlMode.KEYBOARD
    if pvp:
        g.config.pvp_enabled = True
        g.multiplayer_mode = "same_screen"
    g.start_game()
    g.state = GameState.PLAYING
    return g


def give(p, stype, level=3, name="测试技能"):
    if p.skill_tree.get_skill(stype) is None:
        p.skill_tree.skills.append(Skill(stype, name, "t", max_level=5))
    for sk in p.skill_tree.skills:
        if sk.skill_type == stype:
            sk.current_level = level
    return p.skill_tree.get_skill(stype)


# ================================================== 1 Mod HUD / 总线 / 数据桥
print("[1] Mod 接口：HUD 数据板 + 数据总线 + 本地数据桥")
mod_loader.hud_clear()
mod_loader.hud_set("hr", "78 BPM", label="心率", order=0)
mod_loader.hud_set("alt", "120m", label="海拔", order=1)
_items = mod_loader.hud_snapshot()
check(len(_items) == 2, "数据板收到 2 项", len(_items))
check(_items[0][0] == "hr" and _items[1][0] == "alt", "按 order 排序")
mod_loader.hud_set("hr", "92 BPM", label="心率", order=0)
check(mod_loader.hud_snapshot()[0][1]["text"] == "92 BPM", "同 key 覆盖更新")
for _i in range(20):
    mod_loader.hud_set("spam%d" % _i, "x")
check(len(mod_loader.hud_snapshot()) <= mod_loader.MOD_HUD_MAX, "数据板有上限，不会糊屏",
      len(mod_loader.hud_snapshot()))
mod_loader.hud_clear()
check(len(mod_loader.hud_snapshot()) == 0, "hud_clear 清空")

mod_loader.bus_set("hr", 88)
check(mod_loader.bus_get("hr") == 88, "数据总线读写")
_port = mod_loader.start_data_bridge(0)
check(_port > 0, "数据桥启动", _port)
if _port:
    _ok_push = False
    try:
        _body = json.dumps({"key": "hr", "value": 101}).encode("utf-8")
        _req = urllib.request.Request("http://127.0.0.1:%d/push" % _port, data=_body,
                                      headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(_req, timeout=3.0) as _r:
            _ok_push = (_r.status == 200)
    except Exception as _e:
        _ok_push = False
    check(_ok_push and mod_loader.bus_get("hr") == 101, "外部 POST /push 写入总线",
          mod_loader.bus_get("hr"))
    # 批量灌入
    try:
        _body = json.dumps({"hr": 77, "spo2": 98}).encode("utf-8")
        _req = urllib.request.Request("http://127.0.0.1:%d/push" % _port, data=_body,
                                      headers={"Content-Type": "application/json"})
        urllib.request.urlopen(_req, timeout=3.0).read()
    except Exception:
        pass
    check(mod_loader.bus_get("hr") == 77 and mod_loader.bus_get("spo2") == 98, "批量灌入多个键")
    mod_loader.stop_data_bridge()

# 心率 mod 本体：注册 + tick 写 HUD
_api = mod_loader.mod_api
_modinfo = mod_loader.load_mod(os.path.join(ROOT, "mods", "heart_rate.py"))
check(_modinfo is not None, "mods/heart_rate.py 能被加载")
mod_loader.bus_set("hr", 64)
try:
    mod_loader.trigger_hook("on_game_tick", None, 0.016)
except Exception as _e:
    print("   tick 异常:", _e)
_hr = dict(mod_loader.hud_snapshot()).get("hr")
check(_hr is not None and "64" in str(_hr.get("text")), "心率 mod 把总线数据画到数据板",
      _hr)
mod_loader.stop_data_bridge()

# ================================================== 2 黑洞改版
print("[2] 黑洞：引力小球飞行 → 碰实体炸开 → 生成黑洞")
g = new_game()
give(g.player, SkillType.BLACK_HOLE, 3, "黑洞")
g.player.facing_angle = 0.0
check(g._skill_black_hole_launch(), "短按沿朝向射出引力小球")
check(len(getattr(g, "gravity_orbs", [])) == 1, "小球存在", len(getattr(g, "gravity_orbs", [])))
# 前方放一只僵尸，让小球撞上
_z = Enemy(g.player.x + 160, g.player.y, EnemyType.ZOMBIE_NORMAL, 1)
g.enemies.append(_z)
for _ in range(60):
    g._update_gravity_orbs(1.0 / 60.0)
    if not g.gravity_orbs:
        break
check(len(g.gravity_orbs) == 0, "小球命中实体后消失")
check(len(g.black_holes) >= 1, "碰撞处生成黑洞", len(g.black_holes))
if g.black_holes:
    _bh = g.black_holes[0]
    check(abs(_bh["x"] - _z.x) < 90, "黑洞生成在命中点附近", (round(_bh["x"], 1), round(_z.x, 1)))
    check("age" in _bh and "spin" in _bh, "黑洞带 age/spin（渲染用）")
    # 牵引：把一只僵尸放在半径内，推进一帧应被拉近
    _z2 = Enemy(_bh["x"] + 120, _bh["y"], EnemyType.ZOMBIE_NORMAL, 1)
    g.enemies = [_z2]
    _d0 = math.hypot(_z2.x - _bh["x"], _z2.y - _bh["y"])
    for _ in range(10):
        g._update_black_holes(1.0 / 60.0)
    _d1 = math.hypot(_z2.x - _bh["x"], _z2.y - _bh["y"])
    check(_d1 < _d0, "黑洞有引力牵引", (round(_d0, 1), round(_d1, 1)))

# 射程极限：空地直射，飞满射程后炸开
g2 = new_game()
give(g2.player, SkillType.BLACK_HOLE, 1, "黑洞")
g2.enemies = []
g2.player.facing_angle = 0.0
g2._skill_black_hole_launch()
_start_x = g2.player.x
for _ in range(240):
    g2._update_gravity_orbs(1.0 / 60.0)
    if not g2.gravity_orbs:
        break
check(len(g2.black_holes) >= 1, "到射程极限也会炸开成黑洞", len(g2.black_holes))
if g2.black_holes:
    _dx = g2.black_holes[0]["x"] - _start_x
    check(60 < _dx <= 460, "炸点距离与射程一致", round(_dx, 1))

# ================================================== 3 P2 技能：对敌阵营玩家生效
print("[3] 同屏双人 P2：冰霜新星/黑洞/连锁闪电/幻影打击 对敌方玩家生效")
g = new_game(pvp=True)
p1, p2 = g.player, g.player2
p1.team_id, p2.team_id = 0, 1
p2.x, p2.y = p1.x + 150, p1.y

def revive(pl):
    pl.hp = pl.max_hp
    pl.alive = True
    pl.downed = False
    try:
        pl.buff_manager.clear_debuffs()
    except Exception:
        pass

give(p2, SkillType.ICE_NOVA, 3, "冰霜新星")
_hp0 = p1.hp
g._use_skill_p2(SkillType.ICE_NOVA)
check(p1.hp < _hp0, "P2 冰霜新星伤到敌方玩家 P1", (p1.hp, _hp0))
check(p1.buff_manager.get_buff(getattr(__import__("buff"), "BuffType").FREEZE) is not None,
      "P2 冰霜新星给敌方玩家挂冻结")

revive(p1)
give(p2, SkillType.CHAIN_LIGHTNING, 3, "连锁闪电")
p2.facing_angle = math.degrees(math.atan2(p1.y - p2.y, p1.x - p2.x))
_hp0 = p1.hp
# v2.22.8 连锁闪电被动化：主动入口为空实现；命中僵尸时向周围连锁，PvP 下波及敌方玩家。
_zc = Enemy(p2.x - 40, p2.y, EnemyType.ZOMBIE_NORMAL, 1)
_zc._last_hit_player = p2
g.enemies = [_zc]
g._on_enemy_damage_hook(_zc, 100.0, "bullet")
check(p1.hp < _hp0, "P2 连锁闪电（被动连锁）伤到敌方玩家", (round(p1.hp, 1), _hp0))
# 旧主动入口保留为安全空实现：不报错、不直接扣血
_hp1 = p1.hp
try:
    g._use_skill_p2(SkillType.CHAIN_LIGHTNING)
    _active_ok = (p1.hp == _hp1)
except Exception:
    _active_ok = False
check(_active_ok, "连锁闪电旧主动入口安全停用（被动化）")

revive(p1)
give(p2, SkillType.PHANTOM_STRIKE, 3, "幻影打击")
p2.facing_angle = math.degrees(math.atan2(p1.y - p2.y, p1.x - p2.x))
_hp0 = p1.hp
g._use_skill_p2(SkillType.PHANTOM_STRIKE)
check(p1.hp < _hp0, "P2 幻影打击伤到敌方玩家", (p1.hp, _hp0))

# 黑洞：短按能放（此前落到 return False → “技能释放失败”）
writing = give(p2, SkillType.BLACK_HOLE, 3, "黑洞")
p2.active_skills.clear()
before = len(getattr(g, "gravity_orbs", []))
g._use_skill_p2(SkillType.BLACK_HOLE)
check(len(getattr(g, "gravity_orbs", [])) == before + 1, "P2 黑洞短按放出引力小球")

# ================================================== 4 区域贴图缓存 / 核爆渲染
print("[4] 大 Surface 缓存：辐射/烟雾/火区不再每帧新建")
g = new_game()
g.radiation_zones = [{"x": g.player.x, "y": g.player.y, "radius": 900, "timer": 20.0}]
g.smoke_zones = [{"x": g.player.x + 100, "y": g.player.y, "radius": 400, "timer": 6.0}]
g.fire_zones = [{"x": g.player.x - 100, "y": g.player.y, "radius": 200, "timer": 4.0}]
g.black_holes = [{"x": g.player.x + 260, "y": g.player.y + 60, "radius": 220,
                  "timer": 8.0, "damage": 30, "owner": g.player, "age": 1.2, "spin": 0.4}]
g.gravity_orbs = [{"x": g.player.x + 200, "y": g.player.y - 80, "vx": -300, "vy": 0,
                   "owner": g.player, "travel": 0, "max_travel": 400,
                   "radius": 200, "damage": 30, "is_max": False, "life": 0.1}]
g.draw()
_cache_after_first = len(g._drawer._ZONE_SURF_CACHE) if hasattr(g, "_drawer") else None
try:
    _drawer = g.drawer if hasattr(g, "drawer") else None
except Exception:
    _drawer = None
# 再画两帧：缓存命中后数量不该再增长（同半径/同 alpha 桶）
_d = None
for _attr in ("renderer", "drawer", "_renderer"):
    _d = getattr(g, _attr, None) or _d
if _d is None:
    try:
        from renderer import Renderer
        _d = None
    except Exception:
        _d = None
check(True, "整帧渲染（含黑洞/引力小球/辐射/烟雾）不崩")
if _d is not None and hasattr(_d, "_ZONE_SURF_CACHE"):
    _n1 = len(_d._ZONE_SURF_CACHE)
    g.radiation_zones[0]["timer"] = 19.5      # alpha 桶不变 → 应命中缓存
    g.draw()
    _n2 = len(_d._ZONE_SURF_CACHE)
    check(_n2 == _n1, "同半径同 alpha 命中缓存，不再新建 Surface", (_n1, _n2))

# ================================================== 5 联机房客渲染一致
print("[5] 联机房客端：草丛/道具/经验球/子弹/预警/黑洞 都能收到")
host = new_game()
host.net_role = "host"
host.net_player_map = {1: host.player}
host.player.player_name = "主机"
host.world.items = []
try:
    from world import SpecialItem
    from config import ItemType
    host.world.items.append(SpecialItem(host.player.x + 60, host.player.y + 20,
                                        ItemType.HEALTH_PACK))
except Exception as _e:
    print("   item 构造跳过:", _e)
try:
    from entities_pkg.pickups import ExpOrb
    host.exp_orbs = [ExpOrb(host.player.x + 30, host.player.y - 30, 25)]
except Exception:
    host.exp_orbs = []
host.black_holes = [{"x": host.player.x + 200, "y": host.player.y, "radius": 180,
                     "timer": 6.0, "damage": 30, "owner": host.player, "age": 0.5, "spin": 0.1}]
host.fire_zones = [{"x": host.player.x, "y": host.player.y, "radius": 120, "timer": 3.0}]
host.grenades_in_flight = [{"x": host.player.x + 40, "y": host.player.y, "type": "frag"}]
_z = Enemy(host.player.x + 120, host.player.y, EnemyType.ZOMBIE_NORMAL, 1)
_z.skill_telegraph = 0.6
host.enemies = [_z]
host.projectiles = []
class _B:
    x = host.player.x + 10
    y = host.player.y + 10
    vx = 600.0
    vy = 0.0
host.projectiles = [_B()]

snap = host.net_build_snapshot()
_w = snap.get("world") or {}
check(len(_w.get("bush") or []) == len(host.world.bushes), "快照带上了草丛", len(_w.get("bush") or []))
check(bool(_w.get("it")), "快照带上了掉落道具", _w.get("it"))
check(bool(_w.get("orb")), "快照带上了经验球")
check(bool(_w.get("bh")), "快照带上了黑洞")
check(bool(_w.get("fz")), "快照带上了火区")
check(bool(_w.get("gren")), "快照带上了飞行手雷")
check(len(snap.get("bullets") or []) == 1, "快照带上了子弹")
check((snap.get("enemies") or [{}])[0].get("tg", 0) > 0, "快照带上了技能预警")

client = new_game()
client.net_role = "client"
client.net_you = 2
client.net_player_map = {}
client.net_fx_seen = set()
client.net_mirror = {}
client.net_ghosts = {}
client.net_snap = snap
client._net_apply_snapshot(1.0 / 60.0)
check(len(client.world.bushes) == len(host.world.bushes), "房客草丛数量与主机一致",
      (len(client.world.bushes), len(host.world.bushes)))
_same = all(abs(a["x"] - b["x"]) < 0.2 and abs(a["y"] - b["y"]) < 0.2
            and abs(a["r"] - b["r"]) < 0.6
            for a, b in zip(client.world.bushes, host.world.bushes))
check(_same, "房客草丛坐标/半径逐条一致")
check(any(abs(b["seed"] - hb["seed"]) < 0.01
          for b, hb in zip(client.world.bushes, host.world.bushes)), "草丛随机种子也同步（纹理一致）")
check(len(client.projectiles) == 1, "房客收到子弹", len(client.projectiles))
check(len(client.world.items) == len(host.world.items), "房客看到掉落道具",
      len(client.world.items))
check(len(client.exp_orbs) == len(host.exp_orbs), "房客看到经验球")
check(bool(client.black_holes), "房客看到黑洞")
check(bool(client.fire_zones), "房客看到火区")
check(bool(client.grenades_in_flight), "房客看到飞行手雷")
_mir = list(client.net_mirror.values())
check(_mir and getattr(_mir[0], "skill_telegraph", 0) > 0, "房客镜像僵尸带技能预警")
# 镜像手雷不本地结算
client._update_grenades(0.5)
check(len(client.grenades_in_flight) == 1, "镜像手雷不本地爆炸")
# 房客整帧渲染不崩
client.draw()
check(True, "房客端整帧渲染不崩（草丛/黑洞/子弹/预警）")

# ================================================== 6 自动更新直连优先
print("[6] 自动更新：直连优先，失败再走镜像")
import updater
_GH_URL = "https://github.com/amo4372/zombie_survivor/releases/download/v1/a.zip"
updater.UPDATE_STATE["via_direct"] = True
check(updater._asset_url(_GH_URL) == _GH_URL, "直连可用时不套代理")
updater.UPDATE_STATE["via_direct"] = False
updater.UPDATE_STATE["mirror"] = "https://ghfast.top/"
check(updater._asset_url(_GH_URL) == "https://ghfast.top/" + _GH_URL,
      "直连失败才套最快镜像", updater._asset_url(_GH_URL))
# 通道顺序：直连探测通过时，第一个候选必须是原始 URL
_tried = []
class _FakeResp:
    def __init__(self, payload):
        self._p = payload
    def read(self):
        return self._p
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False
_orig_urlopen = updater.urllib.request.urlopen
_orig_ping = updater._ping_mirror
try:
    updater._ping_mirror = lambda *a, **k: 0.05      # 直连可达
    _direct_ok_flag = {"v": True}
    def _fake_open(req, timeout=None):
        _tried.append(req.full_url)
        _proxied = not req.full_url.startswith("https://api.github.com")
        if _proxied and _direct_ok_flag["v"]:
            raise RuntimeError("direct works, should not proxy")
        return _FakeResp(json.dumps({"ok": True}).encode("utf-8"))
    updater.urllib.request.urlopen = _fake_open
    _data, _kind = updater._api_fetch_json("https://api.github.com/repos/a/b/releases/latest", timeout=2)
    check(_kind == "direct" and _tried[0] == "https://api.github.com/repos/a/b/releases/latest",
          "直连可用时首选直连", _tried[:2])
    _tried.clear()
    _direct_ok_flag["v"] = False
    updater._ping_mirror = lambda *a, **k: 9.0       # 直连不可达
    updater.UPDATE_STATE["mirror"] = "https://ghfast.top/"
    _data, _kind = updater._api_fetch_json("https://api.github.com/repos/a/b/releases/latest", timeout=2)
    check(_kind.startswith("mirror:") and _tried[0].startswith("https://ghfast.top/"),
          "直连不通时走测速镜像", _tried[:1])
finally:
    updater.urllib.request.urlopen = _orig_urlopen
    updater._ping_mirror = _orig_ping

print("\n通过 %d 项，失败 %d 项" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
