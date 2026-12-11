# -*- coding: utf-8 -*-
"""v2.10.5 联机可用性：真的跑一局两人对局

用户报的五件事，全部用**真实 socket + 真实输入**验证（不是只读代码判断）：
  1. 客户端能移动（键控 WASD 真正进网络，主机端人也动）
  2. 客户端能开枪（主机产生子弹，客户端能从快照看到子弹）
  3. 客户端技能 / 投掷真正到主机执行，CD 回传，队友能看到施法提示
  4. 同阵营倒地不直接结束，队友靠近能救起（双向都测）
  5. 对局结束双方自动回房间、能立刻再开；房间能选故事 / 无尽 / 限时
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
_V = os.path.join(ROOT, "_vendor")
if os.path.isdir(_V):
    sys.path.insert(0, _V)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
pygame.init()
pygame.display.set_mode((1280, 720))

PASS = FAIL = 0


def check(ok, msg):
    global PASS, FAIL
    if ok:
        PASS += 1
        print("  OK  ", msg)
    else:
        FAIL += 1
        print("  FAIL", msg)


from config import GameState, GameMode, ControlMode, SkillType
try:
    import updater as _up
    _up.verify_assets = lambda: ([], [], "ok")
except Exception:
    pass

from zombie_pkg import Game
from net import GameClient

# ----------------------------------------------------------------------
# 假输入：同一个进程里跑两台 Game，用 WHO 切换"现在是谁在按键"
# ----------------------------------------------------------------------
WHO = {"who": "host"}
KEYS = {"host": {}, "client": {}}
MOUSE = {"host": {"pos": (640, 360), "left": False},
         "client": {"pos": (900, 360), "left": False}}


class _KeyState:
    def __init__(self, mapping):
        self._m = mapping

    def __getitem__(self, k):
        return bool(self._m.get(int(k), False))

    def __len__(self):
        return 512


_orig_key_pressed = pygame.key.get_pressed
_orig_mouse_pressed = pygame.mouse.get_pressed
_orig_mouse_pos = pygame.mouse.get_pos

pygame.key.get_pressed = lambda: _KeyState(KEYS[WHO["who"]])
pygame.mouse.get_pressed = lambda *a, **kw: (1 if MOUSE[WHO["who"]]["left"] else 0, 0, 0)
pygame.mouse.get_pos = lambda: MOUSE[WHO["who"]]["pos"]


def pump_pair(h, c, seconds=0.4, dt=1 / 60.0, clear_enemies=True, on_step=None):
    """交替推进主机 / 客户端（真实 update，含网络收发）。"""
    _t = time.time()
    while time.time() - _t < seconds:
        WHO["who"] = "host"
        try:
            h.update(dt)
        except Exception as e:
            print("  pump host error:", repr(e))
            break
        WHO["who"] = "client"
        try:
            c.update(dt)
        except Exception as e:
            print("  pump client error:", repr(e))
            break
        if clear_enemies:
            try:
                h.enemies = []
            except Exception:
                pass
        if on_step is not None:
            try:
                on_step(h, c)
            except Exception:
                pass
        time.sleep(0.001)


def render(game, tag=""):
    try:
        game.renderer.render()
        return True
    except Exception as e:
        print("  render error%s: %r" % (tag, e))
        return False


PORT = 47841


def make_match(mode="timed", teams=1, map_idx=0, port=PORT):
    h = Game()
    h.config.control_mode = ControlMode.KEYBOARD
    h.config.game_mode = GameMode.TIMED
    h.net_cfg.update({"room_name": "v2105", "port": port, "password": "",
                      "player_name": "房主", "teams": teams, "map": map_idx,
                      "mode": mode})
    ok = h.net_create_room()
    c = Game()
    c.config.control_mode = ControlMode.KEYBOARD
    c.config.game_mode = GameMode.TIMED
    cl = GameClient("127.0.0.1", port, name="小明", password="")
    connected = cl.connect_now()
    c.net_client = cl
    c.net_role = "client"
    c.net_you = cl.you
    c.net_lobby = cl.lobby or {}
    c.state = GameState.NET_LOBBY
    return h, c, cl, bool(ok and connected)


def start_match(h, c, cl):
    cl.poll()
    pump_pair(h, c, 0.35)
    cl.send({"cmd": "ready", "ready": True})
    pump_pair(h, c, 0.25)
    h.net_host_start()
    pump_pair(h, c, 0.35)
    h.net_confirm_loadout("突击步枪", "突击手")
    cl.send({"cmd": "loadout", "weapon": "霰弹枪", "character": "医护兵",
             "weapon_level": 1, "char_level": 1})
    pump_pair(h, c, 0.6)


# ======================================================================
print("[1] 键控移动真的进网络")
h, c, cl, ok = make_match()
check(ok, "建房 + 客户端连接")
start_match(h, c, cl)
check(h.state == GameState.PLAYING and c.state == GameState.PLAYING, "双方进入对局")
check(c.uses_split_screen() is False, "客户端整屏（不再分屏）")

_remote = h.net_player_map.get(int(c.net_you))
check(_remote is not None, "主机为客户端建了远端 Player")

_moved_local = _moved_remote = False
for _key, _label in ((pygame.K_w, "上"), (pygame.K_s, "下"),
                     (pygame.K_a, "左"), (pygame.K_d, "右")):
    _c0 = (c.player.x, c.player.y)
    _r0 = (float(_remote.x), float(_remote.y))
    KEYS["client"] = {_key: True}
    pump_pair(h, c, 0.8)
    _c1 = (c.player.x, c.player.y)
    _r1 = (float(_remote.x), float(_remote.y))
    if abs(_c1[0] - _c0[0]) + abs(_c1[1] - _c0[1]) > 4:
        _moved_local = True
    if abs(_r1[0] - _r0[0]) + abs(_r1[1] - _r0[1]) > 4:
        _moved_remote = True
    if not (_moved_local and _moved_remote):
        print("      方向 %s：客户端Δ=(%.1f,%.1f) 远端Δ=(%.1f,%.1f)" % (
            _label, _c1[0] - _c0[0], _c1[1] - _c0[1], _r1[0] - _r0[0], _r1[1] - _r0[1]))
    if _moved_local and _moved_remote:
        print("      方向 %s：客户端 %.1f,%.1f → %.1f,%.1f" %
              (_label, _c0[0], _c0[1], _c1[0], _c1[1]))
        break
KEYS["client"] = {}
check(_moved_local, "客户端本地按方向键会移动")
check(_moved_remote, "主机看到的远端玩家同步移动（输入真的进网络）")

# ======================================================================
print("[2] 客户端开枪 → 主机产生子弹 → 快照回传")
_shots = {"n": 0}
_orig_fire = h._net_player_fire


def _spy_fire(pl, angle):
    _shots["n"] += 1
    return _orig_fire(pl, angle)


h._net_player_fire = _spy_fire
MOUSE["client"]["left"] = True


def _refill():
    try:
        _w = _remote.get_current_weapon()
        _w.current_ammo = _w.max_ammo if _w.max_ammo != "∞" else "∞"
        _w.is_reloading = False
        _w.reload_timer = 0.0
        _w.cooldown_timer = 0.0
    except Exception:
        pass


_seen_bullets = 0
_t_end = time.time() + 2.5
while time.time() < _t_end:
    _refill()
    pump_pair(h, c, 0.12)
    _seen_bullets = max(_seen_bullets, len(c.projectiles),
                        len((c.net_snap or {}).get("bullets", [])))
    if _seen_bullets > 0:
        break
check(_shots["n"] > 0, "主机收到客户端 shoot（_net_player_fire %d 次）" % _shots["n"])
check(_seen_bullets > 0, "客户端收到子弹快照（%d 发）" % _seen_bullets)
MOUSE["client"]["left"] = False
h._net_player_fire = _orig_fire

# ======================================================================
print("[3] 客户端技能 / 投掷由主机执行，CD 与施法提示回传")
_skill = SkillType.WAR_CRY
try:
    _sk = _remote.skill_tree.get_skill(_skill)
    if _sk is not None:
        _sk.current_level = 1
    _remote.active_skills = {}
    c.floating_texts = []
except Exception:
    pass
c.selected_skill = _skill
c._net_queue_skill(0.0, 1.0)
pump_pair(h, c, 0.12)
check(_skill in (_remote.active_skills or {}), "主机端远端玩家进入技能 CD（技能真的放了）")
check(any(str(_f.get("n")) == _skill.name for _f in (h.net_build_snapshot().get("fx") or [])),
      "快照广播了队友技能事件")
check(any(_skill.name in str(getattr(_t, "text", "")) for _t in (c.floating_texts or [])),
      "客户端弹出队友施法提示")
pump_pair(h, c, 0.3)
check(bool(c.player.active_skills), "客户端应用了技能 CD")
_snap = h.net_build_snapshot()
_me_snap = next((p for p in _snap["players"] if int(p["id"]) == int(c.net_you)), {})
check(bool(_me_snap.get("cd")), "快照下发技能 CD（HUD 能显示冷却）")

# 投掷
try:
    c.selected_throwable = "incendiary"
    try:
        h._ensure_throwable_stock(_remote)
    except Exception:
        _remote.throwables["incendiary"] = 2
    _stock0 = int(_remote.throwables.get("incendiary", 0))
except Exception:
    _stock0 = 0
_throws = {"n": 0}
_orig_throw = h._throw_grenade_aimed


def _spy_throw(angle, ratio):
    _throws["n"] += 1
    return _orig_throw(angle, ratio)


h._throw_grenade_aimed = _spy_throw
c._net_queue_throw(0.0, 1.0)
pump_pair(h, c, 0.2)
check(_throws["n"] >= 1, "客户端按 Q → 主机执行投掷（%d 次）" % _throws["n"])
_stock1 = int(_remote.throwables.get("incendiary", 0))
check(_stock1 == _stock0 - 1, "投掷扣的是远端玩家自己的库存（%d→%d）" % (_stock0, _stock1))
h._throw_grenade_aimed = _orig_throw

# ======================================================================
print("[4] 客户端倒地不直接结束 + 房主靠近能救起")
_remote.hp = 0
_remote.downed = False
pump_pair(h, c, 0.4)
check(_remote.downed is True, "远端玩家进入倒地状态")
check(h.state == GameState.PLAYING, "倒地不等于团灭（本局继续，等待救援）")
try:
    h.player.x, h.player.y = _remote.x + 20, _remote.y + 10
    h.player.hp = h.player.max_hp
except Exception:
    pass
for _ in range(30):
    if not _remote.downed:
        break
    h.player.x, h.player.y = _remote.x + 20, _remote.y + 10
    pump_pair(h, c, 0.2)
check(_remote.downed is False and _remote.alive is True, "房主靠近 3 秒后把人救起")
check(_remote.hp >= int(_remote.max_hp * 0.4),
      "被救起后回到约半血（%d/%d）" % (_remote.hp, _remote.max_hp))
print("   dbg state", h.state, "remote", _remote.downed, _remote.alive, _remote.hp, "perm", getattr(_remote,'permanently_dead',None))
check(h.state == GameState.PLAYING, "救援成功后本局继续")
check(render(h, " (host rescue)") and render(c, " (client rescue)"),
      "救援过程两端渲染不崩")

# ======================================================================
print("[5] 对局结束 → 双方回到房间，可再开一局")
h.result_title = "测试结束"
h.state = GameState.GAME_OVER
WHO["who"] = "host"
h._net_after_update(1 / 60.0)
check(h.net_server.state == "ended", "主机广播 match_end（服务端 ended）")
pump_pair(h, c, 0.3)
check(c.net_match_over is True, "客户端收到 match_end")
h.net_result_timer = 0.05
h._net_after_update(0.1)
check(h.state == GameState.NET_LOBBY, "主机自动回到房间大厅")
check(h.net_server.state == "lobby", "服务端状态重置为 lobby")
pump_pair(h, c, 0.4, clear_enemies=False)
check(c.state == GameState.NET_LOBBY, "客户端收到 to_lobby 一起回大厅")
check(render(h, " (lobby)") and render(c, " (lobby)"), "大厅页渲染通过")
cl.send({"cmd": "ready", "ready": True})
pump_pair(h, c, 0.3, clear_enemies=False)
check(h.net_host_start() is True, "回大厅后可以立刻再开一局")
pump_pair(h, c, 0.5, clear_enemies=False)
check(h.state in (GameState.NET_LOADOUT, GameState.PLAYING), "第二局进入选人/对局")
h.net_leave_session(quiet=True)
c.net_leave_session(quiet=True)

# ======================================================================
print("[6] 反向救援：房主倒地，客户端过来救")
h3, c3, cl3, ok3 = make_match(teams=1, port=PORT + 3)
start_match(h3, c3, cl3)
check(ok3 and h3.state == GameState.PLAYING, "合作局开局")
_remote3 = h3.net_player_map.get(int(c3.net_you))
h3.player.hp = 0
h3.player.downed = False
pump_pair(h3, c3, 0.4)
check(h3.player.downed is True, "房主倒地")
check(h3.state == GameState.PLAYING, "房主倒地后本局继续（等客户端救）")
try:
    _remote3.x, _remote3.y = h3.player.x + 15, h3.player.y + 5
except Exception:
    pass
for _ in range(30):
    if not h3.player.downed:
        break
    try:
        _remote3.x, _remote3.y = h3.player.x + 15, h3.player.y + 5
    except Exception:
        pass
    pump_pair(h3, c3, 0.2)
check(h3.player.downed is False and h3.player.alive, "客户端靠近 3 秒后把房主救起")
check(h3.state == GameState.PLAYING, "反向救援后本局继续")

# ======================================================================
print("[7] 连续实机对打 10 秒（僵尸在场，不手动清场）")
# 确定性生成僵尸，验证"主机刷 → 快照 → 客户端镜像"链路
try:
    from entities_pkg.enemy import Enemy
    from config import EnemyType as _ET
    _pt = h3._random_spawn_center()
    for _i in range(4):
        h3.enemies.append(Enemy(_pt.x + 240 + _i * 40, _pt.y + 140,
                                _ET.ZOMBIE_NORMAL, 1, h3.config.difficulty))
except Exception as _e:
    print("  spawn error:", repr(_e))

KEYS["client"] = {pygame.K_a: True}
KEYS["host"] = {pygame.K_d: True}
MOUSE["client"]["left"] = True
MOUSE["host"]["left"] = True

_stats = {"max_enemies": len(h3.enemies), "max_snap": 0, "bad": 0, "frames": 0}


def _sample(host, cli):
    _stats["frames"] += 1
    _stats["max_enemies"] = max(_stats["max_enemies"], len(host.enemies))
    _stats["max_snap"] = max(_stats["max_snap"], len((cli.net_snap or {}).get("enemies", [])))
    try:
        if (abs(float(_remote3.x) - float(cli.player.x)) +
                abs(float(_remote3.y) - float(cli.player.y)) > 400):
            _stats["bad"] += 1
    except Exception:
        pass


_t_end = time.time() + 10.0
while time.time() < _t_end:
    pump_pair(h3, c3, 0.25, clear_enemies=False, on_step=_sample)
    # 只验证联机链路：把限时倒计时和两人血量顶住，避免测试自己把局打完
    try:
        h3.horde_manager.race_time_left = 300.0
        for _pl in (h3.player, _remote3):
            _pl.hp = _pl.max_hp
            _pl.downed = False
            _pl.alive = True
            _pl.permanently_dead = False
    except Exception:
        pass
print("    [debug] final states host=%s client=%s leveling=%s" % (
    h3.state, c3.state,
    [getattr(_p, "upgrade_paused", None) for _p in (h3.player, _remote3)]))
check(h3.state == GameState.PLAYING and c3.state == GameState.PLAYING,
      "10 秒对打后双方仍在对局中（%d 帧）" % _stats["frames"])
check(_stats["bad"] <= 3, "两端玩家位置基本同步（超差帧 %d）" % _stats["bad"])
check(_stats["max_enemies"] >= 1, "对局内出现过僵尸（峰值 %d 只）" % _stats["max_enemies"])
check(_stats["max_snap"] >= 1, "客户端收到僵尸快照（峰值 %d 只）" % _stats["max_snap"])
check(render(h3, " (long host)") and render(c3, " (long client)"),
      "长时间对局两端渲染不崩")
KEYS["client"] = {}
KEYS["host"] = {}
MOUSE["client"]["left"] = False
MOUSE["host"]["left"] = False
h3.net_leave_session(quiet=True)
c3.net_leave_session(quiet=True)

# ======================================================================
print("[8] 房间模式：无尽 / 故事")
for _mode, _want in (("endless", GameMode.ENDLESS), ("story", GameMode.STORY)):
    _port = PORT + (1 if _mode == "endless" else 2)
    _h, _c, _cl, _ok = make_match(mode=_mode, teams=1, map_idx=3, port=_port)
    start_match(_h, _c, _cl)
    check(getattr(_h.config, "game_mode", None) == _want and
          getattr(_c.config, "game_mode", None) == _want,
          "房间模式 %s 双端生效（host=%s client=%s）"
          % (_mode, getattr(_h.config, "game_mode", None),
             getattr(_c.config, "game_mode", None)))
    check(getattr(_h, "current_map", None) == getattr(_c, "current_map", None),
          "%s 模式两端地图一致（%s）" % (_mode, getattr(_h, "current_map", None)))
    check(render(_h, " (%s host)" % _mode) and render(_c, " (%s client)" % _mode),
          "%s 模式对局渲染通过" % _mode)
    if _mode == "story":
        check(_h.current_map is not None and _h.map_config is not None,
              "故事模式地图/章节数据就绪")
    _h.net_leave_session(quiet=True)
    _cl.close()

# ======================================================================
print("[9] 真实鼠标点击创建房间页的「模式」按钮")
_ui = Game()
_ui.state = GameState.NET_CREATE_ROOM
_ui.net_cfg["mode"] = "timed"
WHO["who"] = "host"


def _click_at(pos):
    MOUSE["host"]["pos"] = pos
    MOUSE["host"]["left"] = True
    for _ in range(3):
        _ui.renderer.render()
    MOUSE["host"]["left"] = False
    for _ in range(3):
        _ui.renderer.render()


_click_at((232, 452))
check(_ui.net_cfg.get("mode") == "endless", "点『无尽』按钮切到无尽（%s）" % _ui.net_cfg.get("mode"))
_click_at((364, 452))
check(_ui.net_cfg.get("mode") == "story", "点『故事』按钮切到故事（%s）" % _ui.net_cfg.get("mode"))
_click_at((100, 452))
check(_ui.net_cfg.get("mode") == "timed", "点『限时』按钮切回限时（%s）" % _ui.net_cfg.get("mode"))
check(render(_ui, " (create room)"), "创建房间页渲染通过")
MOUSE["host"]["left"] = False

# 收尾：还原被替换的 pygame 函数
pygame.key.get_pressed = _orig_key_pressed
pygame.mouse.get_pressed = _orig_mouse_pressed
pygame.mouse.get_pos = _orig_mouse_pos

print("\n==== v2.10.5 联机对局测试：%d 通过 / %d 失败 ====" % (PASS, FAIL))
sys.exit(0 if FAIL == 0 else 1)
