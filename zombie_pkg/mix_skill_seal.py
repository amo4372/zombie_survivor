# -*- coding: utf-8 -*-
"""伪神使徒「技能封印」逻辑（v2.22.7-internal6 起独立模块）。

机制：
- 伪神的 4 位使徒全部存活（活跃）时，玩家的全部主动技能被封印；
- 每有一位使徒进入沉睡，解锁约 1/4 的主动技能（按技能序号对使徒数取模分组）；
- 使徒被全体复活后，封印重新收紧。
- P1-P4 同口径；网络客户端只信任主机下发的 `as` 快照。

注意：本模块只做判定 / 提示 / 快照，不负责渲染（锁链绘制在 renderer_pkg/draw_play.py）。
"""


class SkillSealMixin:
    # ------------------------------------------------- 主动技能列表
    def _player_active_skill_list(self, player):
        """该玩家已解锁的主动技能，按技能树顺序稳定排列（用于均分封印）。"""
        # 冷却表中的技能一律视为主动技，兼容个别技能 is_active 标记漏配
        try:
            import config as _cfg
            _cd_types = set(getattr(_cfg, "SKILL_COOLDOWNS", {}).keys())
        except Exception:
            _cd_types = set()
        out = []
        try:
            tree = getattr(player, "skill_tree", None)
            skills = getattr(tree, "skills", None)
            if isinstance(skills, dict):
                skills = list(skills.values())
            if skills:
                for sk in skills:
                    try:
                        if int(getattr(sk, "current_level", 0) or 0) <= 0:
                            continue
                        st = getattr(sk, "skill_type", None)
                        is_active = bool(getattr(sk, "is_active", False))
                        if st is not None and (is_active or st in _cd_types) \
                                and st not in out:
                            out.append(st)
                    except Exception:
                        continue
        except Exception:
            out = []
        if not out:
            for st in _cd_types:
                if st not in out:
                    out.append(st)
        return out

    # ------------------------------------------------- 封印状态
    def _apostle_seal_state(self):
        """返回 (使徒总数, 沉睡数)；伪神战未进行/伪神已死时返回 None（不封印）。"""
        try:
            # 网络客户端：只信主机快照
            if getattr(self, "net_role", None) == "client":
                v = getattr(self, "_net_apostle_seal", None)
                if not v:
                    return None
                return int(v[0]), int(v[1])
            st = getattr(self, "falsegod", None)
            if not st:
                return None
            god = st.get("god")
            if god is None or not getattr(god, "alive", False):
                return None
            apostles = [a for a in (st.get("apostles") or []) if a is not None]
            total = len(apostles)
            if total <= 0:
                total = 4
            sleeping = sum(1 for a in apostles
                           if getattr(a, "apostle_sleeping", False))
            return total, sleeping
        except Exception:
            return None

    def _apostle_skill_locked(self, player, skill_type):
        """使徒全在时封锁全部主动技能；每沉睡一个使徒解锁 1/total（约25%）。

        按技能在主动列表中的序号对 total 取模，把技能均匀分到 total 个组，
        沉睡 k 个使徒时解锁第 0..k-1 组，其余仍被封印。P1-P4 同口径。
        """
        try:
            state = self._apostle_seal_state()
            if not state or skill_type is None:
                return False
            total, sleeping = state
            if total <= 0 or sleeping >= total:
                return False
            acts = self._player_active_skill_list(player)
            try:
                idx = acts.index(skill_type)
            except ValueError:
                # 不在技能树里的特殊主动技：封印期间保守封锁，避免绕过
                return True
            return (idx % total) >= sleeping
        except Exception:
            return False

    def _skill_block_reason(self, player, skill_type):
        """返回 None 或 'seal'（使徒封印）。纯判定，无副作用。"""
        try:
            if self._apostle_skill_locked(player, skill_type):
                return "seal"
        except Exception:
            return None
        return None

    def _skill_seal_block_cast(self, player, skill_type):
        """玩家尝试释放被封印的技能：提示并返回 True（调用方应中止释放）。"""
        try:
            if self._skill_block_reason(player, skill_type) != "seal":
                return False
            try:
                from ui_pkg.fx import FloatingText
                _st = self._apostle_seal_state() or (4, 0)
                msg = "使徒封印中（沉睡 %d/%d），技能无法释放!" % (_st[1], _st[0])
                self.floating_texts.append(FloatingText(
                    getattr(player, "x", 0), getattr(player, "y", 0) - 42,
                    msg, color=(150, 190, 255), lifetime=1.5))
            except Exception:
                pass
            try:
                self.assets.play_sound_random(["ui_click"])
            except Exception:
                pass
            return True
        except Exception:
            return False

    # ------------------------------------------------- 网络快照
    def _apostle_seal_snapshot(self):
        s = self._apostle_seal_state()
        return [int(s[0]), int(s[1])] if s else None

    def _apostle_apply_seal_snapshot(self, data):
        try:
            if data and len(data) >= 2:
                self._net_apostle_seal = (int(data[0]), int(data[1]))
            else:
                self._net_apostle_seal = None
        except Exception:
            self._net_apostle_seal = None
