import os
import json
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""图鉴系统模块 - 怪物图鉴和武器图鉴"""

# ============================================================
# 怪物图鉴数据
# ============================================================
MONSTER_CODEX = {
    # === 基础僵尸 ===
    "ZOMBIE_NORMAL": {
        "name": "普通僵尸",
        "category": "基础",
        "description": "最常见的感染者，行动缓慢但数量众多。它们是归巢因子初期感染的产物，保留了基本的移动能力。",
        "stats": {"hp": "50", "speed": "慢", "damage": "10", "exp": "10"},
        "threat": "低",
        "weakness": "头部",
        "lore": "夜莺-9投放后第一批被感染的人类。他们的身体机能严重退化，但仍保留着对活物的本能渴望。",
    },
    "ZOMBIE_FAST": {
        "name": "疾速僵尸",
        "category": "基础",
        "description": "变异后肌肉纤维异常发达的感染者，移动速度极快，擅长突袭。",
        "stats": {"hp": "35", "speed": "极快", "damage": "12", "exp": "15"},
        "threat": "中",
        "weakness": "体力不支",
        "lore": "感染了深层归巢株的跑者，他们的肾上腺素分泌异常，能够在短时间内爆发出惊人的速度。",
    },
    "ZOMBIE_TANK": {
        "name": "坦克僵尸",
        "category": "基础",
        "description": "体型巨大的感染者，皮肤角质化，拥有极高的生命值和防御力。",
        "stats": {"hp": "200", "speed": "极慢", "damage": "25", "exp": "30"},
        "threat": "高",
        "weakness": "行动迟缓",
        "lore": "归巢因子与巨人症结合的产物，他们的骨骼和肌肉异常增生，成为移动的肉墙。",
    },
    # === 远程僵尸 ===
    "ZOMBIE_RANGED": {
        "name": "远程僵尸",
        "category": "远程",
        "description": "能够投掷物体的感染者，保留了一定的智力和投掷能力。",
        "stats": {"hp": "40", "speed": "中", "damage": "15", "exp": "20"},
        "threat": "中",
        "weakness": "近战脆弱",
        "lore": "感染前可能是运动员或士兵，他们保留了投掷技能，会用周围的杂物攻击幸存者。",
    },
    "ZOMBIE_SPITTER": {
        "name": "吐酸僵尸",
        "category": "远程",
        "description": "体内产生强腐蚀性酸液的感染者，能够远程喷射酸液攻击。",
        "stats": {"hp": "30", "speed": "中", "damage": "18", "exp": "22"},
        "threat": "中",
        "weakness": "酸液储备有限",
        "lore": "胃部变异产生强酸的怪物，他们的唾液能够腐蚀金属，是幸存者的噩梦。",
    },
    "ZOMBIE_HUNTER": {
        "name": "猎人僵尸",
        "category": "远程",
        "description": "精准的远程射手，能够使用简易武器进行远距离攻击。",
        "stats": {"hp": "35", "speed": "中", "damage": "25", "exp": "30"},
        "threat": "高",
        "weakness": "换弹间隙",
        "lore": "感染前的猎人或士兵，他们保留了射击技能，是最危险的远程感染者之一。",
    },
    # === 特殊僵尸 ===
    "ZOMBIE_EXPLODER": {
        "name": "爆炸僵尸",
        "category": "特殊",
        "description": "体内积聚可燃气体的感染者，靠近目标后会自爆造成范围伤害。",
        "stats": {"hp": "30", "speed": "中", "damage": "50", "exp": "25"},
        "threat": "高",
        "weakness": "远程击杀",
        "lore": "体内甲烷气体异常积聚的怪物，他们的身体就是一颗定时炸弹。",
    },
    "ZOMBIE_CRAWLER": {
        "name": "爬行者",
        "category": "特殊",
        "description": "下半身退化的感染者，只能爬行移动，体型小难以命中。",
        "stats": {"hp": "20", "speed": "快", "damage": "8", "exp": "12"},
        "threat": "中",
        "weakness": "血量低",
        "lore": "下半身腐烂脱落的感染者，他们用双手爬行，经常从意想不到的角度发起攻击。",
    },
    "ZOMBIE_SPLITTER": {
        "name": "分裂者",
        "category": "特殊",
        "description": "死亡后会分裂成两个小僵尸的感染者，难以彻底消灭。",
        "stats": {"hp": "60", "speed": "中", "damage": "15", "exp": "28"},
        "threat": "高",
        "weakness": "分裂体脆弱",
        "lore": "细胞具有极强再生能力的怪物，即使被击杀也会分裂出更多的小感染者。",
    },
    "ZOMBIE_SHIELD": {
        "name": "盾兵僵尸",
        "category": "特殊",
        "description": "手持 improvised 盾牌的感染者，正面攻击伤害大幅降低。",
        "stats": {"hp": "80", "speed": "慢", "damage": "18", "exp": "25"},
        "threat": "中",
        "weakness": "侧翼和背后",
        "lore": "感染前的防暴警察，他们手持盾牌，正面几乎无敌。",
    },
    "ZOMBIE_HEALER": {
        "name": "治疗僵尸",
        "category": "特殊",
        "description": "能够释放治疗波的感染者，会为周围的僵尸恢复生命值。",
        "stats": {"hp": "45", "speed": "慢", "damage": "8", "exp": "35"},
        "threat": "高",
        "weakness": "优先击杀",
        "lore": "归巢因子与某种未知生物能量结合的产物，他们能够释放治疗波，是僵尸群中的核心支援。",
    },
    "ZOMBIE_PHANTOM": {
        "name": "幻影僵尸",
        "category": "特殊",
        "description": "能够短暂隐身的感染者，擅长偷袭和伏击。",
        "stats": {"hp": "40", "speed": "快", "damage": "20", "exp": "30"},
        "threat": "高",
        "weakness": "隐身时仍有轮廓",
        "lore": "皮肤能够折射光线的变异体，他们可以短暂隐身，是最难以防范的感染者之一。",
    },
    "ZOMBIE_WRAITH": {
        "name": "怨灵",
        "category": "特殊",
        "description": "能够穿墙的灵体感染者，还能释放恐惧光环影响玩家。",
        "stats": {"hp": "35", "speed": "快", "damage": "15", "exp": "30"},
        "threat": "极高",
        "weakness": "恐惧效果可抵抗",
        "lore": "归巢因子与某种超自然力量结合的产物，他们能够穿透墙壁，散发的气息会让幸存者感到恐惧。",
    },
    "ZOMBIE_LEAPER": {
        "name": "跳跃僵尸",
        "category": "特殊",
        "description": "腿部肌肉异常发达的感染者，能够远距离扑击目标。",
        "stats": {"hp": "45", "speed": "中", "damage": "22", "exp": "25"},
        "threat": "高",
        "weakness": "扑击后硬直",
        "lore": "腿部变异的感染者，他们能够跳跃数米远，从天而降发起攻击。",
    },
    "ZOMBIE_CORPSE_EATER": {
        "name": "食尸者",
        "category": "特殊",
        "description": "以尸体为食的感染者，吞噬尸体后会变得更加强大。",
        "stats": {"hp": "55", "speed": "中", "damage": "16", "exp": "28"},
        "threat": "中",
        "weakness": "进食时脆弱",
        "lore": "嗜食同类的怪物，他们通过吞噬其他感染者的尸体来增强自己的力量。",
    },
    # === 新增僵尸 ===
    "ZOMBIE_BOMBER": {
        "name": "爆破手",
        "category": "特殊",
        "description": "能够投掷炸弹的感染者，擅长范围攻击和区域封锁。",
        "stats": {"hp": "40", "speed": "中", "damage": "20", "exp": "28"},
        "threat": "高",
        "weakness": "炸弹有引信延迟",
        "lore": "感染前的爆破专家，他们保留了制作和投掷炸弹的技能，能够制造大范围爆炸。",
    },
    "ZOMBIE_FROST": {
        "name": "冰霜僵尸",
        "category": "特殊",
        "description": "体内温度极低的感染者，攻击会附带减速效果。",
        "stats": {"hp": "45", "speed": "慢", "damage": "12", "exp": "25"},
        "threat": "中",
        "weakness": "火焰伤害",
        "lore": "归巢因子与某种低温变异结合的产物，他们的身体温度低于冰点，触碰会造成冻伤。",
    },
    "ZOMBIE_VENOM": {
        "name": "剧毒僵尸",
        "category": "特殊",
        "description": "携带剧毒的感染者，攻击会造成持续中毒伤害。",
        "stats": {"hp": "30", "speed": "快", "damage": "8", "exp": "26"},
        "threat": "高",
        "weakness": "解毒剂",
        "lore": "体内产生剧毒的变异体，他们的每一次攻击都会注入毒素，让受害者慢慢死去。",
    },
    "ZOMBIE_BERSERKER": {
        "name": "狂暴僵尸",
        "category": "精英",
        "description": "血量越低越狂暴的感染者，低血量时速度和伤害大幅提升。",
        "stats": {"hp": "80", "speed": "中", "damage": "18", "exp": "35"},
        "threat": "极高",
        "weakness": "快速击杀",
        "lore": "肾上腺素异常分泌的怪物，他们在受伤后会进入狂暴状态，越战越勇。",
    },
    "ZOMBIE_GHOUL": {
        "name": "食尸鬼",
        "category": "特殊",
        "description": "嗜血的感染者，攻击有概率造成流血效果。",
        "stats": {"hp": "50", "speed": "中", "damage": "10", "exp": "28"},
        "threat": "中",
        "weakness": "止血带",
        "lore": "嗜食血肉的怪物，他们的牙齿和爪子锋利无比，能够造成持续流血的伤口。",
    },
    "ZOMBIE_SHAMAN": {
        "name": "萨满僵尸",
        "category": "特殊",
        "description": "能够为周围僵尸提供增益的感染者，是僵尸群中的核心支援。",
        "stats": {"hp": "35", "speed": "慢", "damage": "8", "exp": "32"},
        "threat": "高",
        "weakness": "优先击杀",
        "lore": "感染前的部落萨满，他们保留了某种神秘的仪式能力，能够增强周围僵尸的力量。",
    },
    "ZOMBIE_JUGGERNAUT": {
        "name": "重甲僵尸",
        "category": "特殊",
        "description": "身披重甲的感染者，拥有极高的护甲和生命值。",
        "stats": {"hp": "200", "speed": "极慢", "damage": "30", "exp": "50"},
        "threat": "极高",
        "weakness": "破甲武器",
        "lore": "感染前的重装士兵，他们身披重甲，普通攻击几乎无法造成伤害。",
    },
    # === v2.16.0 铁砧公约正规军（活人，会用枪） ===
    "ENEMY_SOLDIER": {
        "name": "公约列兵",
        "category": "正规军",
        "description": "铁砧公约的制式步兵。三人一组推进，交替掩护，步枪三点射专打露头的目标。",
        "stats": {"生命": "偏低", "移动": "正常", "杀伤": "中等", "交战距离": "中距"},
        "threat": "中",
        "weakness": "护甲薄、怕近身贴脸",
        "lore": "边境线对面的人。他们不吼叫、不扑咬，只会压低身形、互相打手势，然后一起开火——这比嚎叫更难缠。",
    },
    "ENEMY_SNIPER": {
        "name": "公约狙击手",
        "category": "正规军",
        "description": "躲在交火线外的射手。开火前会亮起一道红色瞄准线，给对手极短的闪避窗口。",
        "stats": {"生命": "很低", "移动": "慢", "杀伤": "很高", "交战距离": "远距"},
        "threat": "高",
        "weakness": "瞄准线暴露位置",
        "lore": "静默档案里被标为「猎手」。他们从不开第二枪——如果第一枪没中，说明目标已经躲进掩体了。",
    },
    "ENEMY_HEAVY": {
        "name": "公约重机枪手",
        "category": "正规军",
        "description": "背着弹链箱的压制手。走得慢，但一轮长点射能把整条街封死。",
        "stats": {"生命": "高", "移动": "慢", "杀伤": "中（持续）", "交战距离": "中距"},
        "threat": "高",
        "weakness": "转向慢，绕后可破",
        "lore": "铁砧公约的班组核心。他们的任务不是打死谁，而是让对面谁都不敢抬头。",
    },
    "ENEMY_SAPPER": {
        "name": "公约工兵",
        "category": "正规军",
        "description": "负责破障与投掷的工兵，会往掩体后甩手雷和燃烧瓶，逼人离开死角。",
        "stats": {"生命": "中", "移动": "较快", "杀伤": "范围", "交战距离": "中近"},
        "threat": "中",
        "weakness": "投掷前摇明显",
        "lore": "story_data 里那句「铁砧公约的工兵正在埋雷」，说的就是他们。埋雷是本职，扔雷只是顺手。",
    },
    "ENEMY_SPECIAL": {
        "name": "公约特种兵",
        "category": "正规军",
        "description": "轻装突进单位，速度接近疾速僵尸，专门从侧翼切进阵型打短点射。",
        "stats": {"生命": "中", "移动": "极快", "杀伤": "中高", "交战距离": "中近"},
        "threat": "高",
        "weakness": "血量不高，换弹间隙可反打",
        "lore": "他们不穿重甲，因为任务从来不是硬碰硬——是从你以为安全的那一侧出现。",
    },
    "ENEMY_OFFICER": {
        "name": "公约军官",
        "category": "正规军",
        "description": "小队指挥。本人火力一般，但会持续给周围士兵加成伤害与射速，还会用无线电叫增援。",
        "stats": {"生命": "中", "移动": "正常", "杀伤": "低", "光环": "强化周围士兵"},
        "threat": "极高",
        "weakness": "优先击杀可瓦解整组火力",
        "lore": "丢掉军官，剩下的兵会按规程继续打；但只要他还在喊话，那一组人就永远不会退。",
    },
    # === 精英怪 ===
    "ELITE_BRUTE": {
        "name": "精英蛮兵",
        "category": "精英",
        "description": "经过二次变异的强力感染者，拥有极高的血量和重击能力。",
        "stats": {"hp": "300", "speed": "慢", "damage": "35", "exp": "80"},
        "threat": "极高",
        "weakness": "重击前摇",
        "lore": "归巢因子深度变异的产物，他们是僵尸群中的精锐战士，每一击都能造成毁灭性伤害。",
    },
    "ELITE_ASSASSIN": {
        "name": "精英刺客",
        "category": "精英",
        "description": "高速高爆发的精英感染者，擅长瞬间秒杀目标。",
        "stats": {"hp": "120", "speed": "极快", "damage": "45", "exp": "75"},
        "threat": "极高",
        "weakness": "血量较低",
        "lore": "感染前的杀手，他们保留了暗杀技能，能够在瞬间发起致命攻击。",
    },
    "ELITE_SORCERER": {
        "name": "精英术士",
        "category": "精英",
        "description": "掌握远程法术的精英感染者，能够释放多种元素攻击。",
        "stats": {"hp": "150", "speed": "中", "damage": "40", "exp": "85"},
        "threat": "极高",
        "weakness": "施法前摇",
        "lore": "归巢因子与某种未知能量结合的产物，他们能够释放元素法术，是最危险的远程精英。",
    },
    "ELITE_GUARDIAN": {
        "name": "精英守卫",
        "category": "精英",
        "description": "拥有护盾和治疗能力的精英感染者，是僵尸群中的坚固防线。",
        "stats": {"hp": "250", "speed": "慢", "damage": "25", "exp": "90"},
        "threat": "极高",
        "weakness": "护盾可破",
        "lore": "感染前的精英守卫，他们拥有能量护盾和治疗能力，是最难攻克的精英之一。",
    },
    # === Boss ===
    "BOSS_LONG": {
        "name": "龙某·第七席",
        "category": "Boss",
        "description": "归民九席中的工程席，能指挥工蚁群修复路障、架设缆线，也会亲自抡起钢梁。",
        "stats": {"hp": "1000", "speed": "中", "damage": "40", "exp": "200"},
        "threat": "Boss",
        "weakness": "阶段转换时会短暂恢复人声",
        "lore": "主角的大学室友。夜莺-9投放后，他自愿走进零号井的翻译机，把维生系统接上，换取一个能替归民说话的席位。他不认为自己死了，只认为自己换了一种语法。",
    },
    "BOSS_XIANG": {
        "name": "向某·第九席",
        "category": "Boss",
        "description": "归民九席中的外交席，用记者证、录音笔和一支不常开火的枪谈判。",
        "stats": {"hp": "1500", "speed": "快", "damage": "50", "exp": "300"},
        "threat": "Boss",
        "weakness": "谈判阶段不会主动追击",
        "lore": "主角的大学室友，战地记者。她是第一个被归民推举为“第九席”的人类，也是第一个把《归民独立宣言》带出地面的人。她记得主角，但不再只属于自己。",
    },
    "BOSS_MUTANT": {
        "name": "白垩-7",
        "category": "Boss",
        "description": "赫尔维亚“白垩-7”实验体，保留语言能力，会要求你把它从净化名单里划掉。",
        "stats": {"hp": "2000", "speed": "中", "damage": "60", "exp": "400"},
        "threat": "Boss",
        "weakness": "连招间隙",
        "lore": "白垩计划的第七号实验体。它能说话、会排队、会疼，也会在战斗间隙问你：净化指令里，有没有我的编号？",
    },
    "BOSS_QUEEN": {
        "name": "第一执政",
        "category": "Boss",
        "description": "归民九席轮流借用的一具身体，负责对外宣布“我们不是武器”。",
        "stats": {"hp": "1800", "speed": "慢", "damage": "45", "exp": "500"},
        "threat": "Boss",
        "weakness": "换席时会出现短暂停顿",
        "lore": "九席不设王。第一执政只是一个轮流使用的身体和一张对外签字的嘴。它说的每一句话，都要经过九个记忆集群表决。",
    },
    "BOSS_TITAN": {
        "name": "铁砧壁垒 T-04",
        "category": "Boss",
        "description": "铁砧公约的“壁垒”计划产物，编号T-04，被装上腿和扩音器，用来守一扇从没属于它的门。",
        "stats": {"hp": "3000", "speed": "极慢", "damage": "80", "exp": "600"},
        "threat": "Boss",
        "weakness": "行动迟缓",
        "lore": "赫尔维亚说它是防御工事。防御工事不会走路，所以他们给它装了腿；防御工事不会说话，所以他们给它装了扩音器。它守的门后，没有它的家。",
    },
    "BOSS_WANG": {
        "name": "王某·守门人",
        "category": "Boss",
        "description": "联合情报局特派员，主角晋升令的签字人，手持枪械与死神镰刀双形态切换。",
        "stats": {"hp": "8000", "speed": "快", "damage": "120", "exp": "1500"},
        "threat": "Boss",
        "weakness": "死神镰刀（需击败他才能解锁）",
        "lore": "主角的大学室友，S-7名单的经办人。他把主角送上前线、送上直升机、送进零号井，只为找一个能活着听完九席话的人。他站在能结束战争的那一边，但没人知道他签过多少份互相矛盾的命令。",
    },
    "BOSS_A150": {
        "name": "A-150 猎钩",
        "category": "Boss",
        "description": "赫尔维亚第 150 号人体强化实验体。仍属人类，却已不是士兵——钩爪把猎物拽到面前，再用连招收尾。",
        "stats": {"hp": "8800", "speed": "中", "damage": "46/段", "exp": "1400"},
        "threat": "Boss",
        "weakness": "钩爪飞行途中可绕侧；连招收招前拉开距离",
        "lore": "编制上它属于敌国第 150 特种作业营，档案里只有一行字：受试者自愿。它保留了士兵的习惯——先拉开距离点射，再找机会把人拽过来。它不喊口号，只在出手前说一句“别跑”。残血之后血清开始反噬，动作更快，钩索一次甩出两条。",
    },
    "BOSS_FALSEGOD": {
        "name": "伪神",
        "category": "Boss",
        "description": "终焉本身。不投掷，不奔逃，只以领域与易位改写生死；四柱未折之时，祂不受寸伤。",
        "stats": {"hp": "不可窥", "speed": "不动", "damage": "不可窥", "exp": "不可窥"},
        "threat": "终焉",
        "weakness": "先折四柱，方见血；灰圈勿立，绿圈可生，红圈当避",
        "lore": "吾非所造，吾即终焉。非吾不在，乃汝眼未开。此处无生门，唯余吾。",
    },
    "APOSTLE_FALSEGOD": {
        "name": "伪神使徒",
        "category": "Boss",
        "description": "伪神的四枚锚。以宽幅横扫逼人近身，以长方形走廊冲撞，亦会在走廊尽头处决；法术型原地处决圈落于脚下，中者不赦。",
        "stats": {"hp": "7200", "speed": "快", "damage": "横扫/冲撞", "exp": "1200"},
        "threat": "Boss",
        "weakness": "走廊边缘可极限躲过；原地处决圈只能提前离开；每个使徒为伪神提供 25% 伤害抗性",
        "lore": "四柱镇世。它们不劝，只判；虚线与圈，皆是祂写下的句读。",
    },
}

# ============================================================
# 武器图鉴数据
# ============================================================
WEAPON_CODEX = {
    # === 近战武器 ===
    "KNIFE": {
        "name": "匕首",
        "category": "近战",
        "description": "锋利的近战武器，攻击速度快，适合近身搏斗。",
        "stats": {"damage": "15", "fire_rate": "极快", "range": "短", "ammo": "无限"},
        "rarity": "普通",
        "lore": "幸存者最常用的近战武器，轻便且致命。",
    },
    "BAT": {
        "name": "棒球棍",
        "category": "近战",
        "description": "沉重的钝器，伤害较高但攻击速度较慢。",
        "stats": {"damage": "25", "fire_rate": "中", "range": "中", "ammo": "无限"},
        "rarity": "普通",
        "lore": "末日中最容易找到的武器之一，一棍下去就能让僵尸脑袋开花。",
    },
    "CHAINSAW": {
        "name": "电锯",
        "category": "近战",
        "description": "高伤害的近战武器，能够持续造成伤害。",
        "stats": {"damage": "40", "fire_rate": "持续", "range": "短", "ammo": "燃料"},
        "rarity": "稀有",
        "lore": "电锯惊魂的末日版本，没有什么比电锯更能让僵尸感到恐惧了。",
    },
    "SCYTHE": {
        "name": "死神镰刀",
        "category": "近战",
        "description": "传说级武器，击败终极Boss王某后才能解锁。近战收割，换弹蓄力时可向前扔出并飞回，同时拥有远距离挥砍。",
        "stats": {"damage": "70", "fire_rate": "中", "range": "远", "ammo": "蓄力"},
        "rarity": "传说",
        "lore": "王某手中的死神之镰，收割过无数生命。击败他，这把传说武器才为你所有。",
        "unlock_hint": "击败王某后解锁（3000金币）",
    },
    # === 手枪 ===
    "PISTOL": {
        "name": "手枪",
        "category": "手枪",
        "description": "基础的远程武器，平衡了伤害和射速。",
        "stats": {"damage": "20", "fire_rate": "中", "range": "中", "ammo": "12"},
        "rarity": "普通",
        "lore": "最常见的枪械，每个幸存者都应该学会使用。",
    },
    "REVOLVER": {
        "name": "左轮手枪",
        "category": "手枪",
        "description": "高伤害的手枪，但射速较慢，弹容量小。",
        "stats": {"damage": "45", "fire_rate": "慢", "range": "中", "ammo": "6"},
        "rarity": "稀有",
        "lore": "经典的左轮手枪，每一发子弹都充满了力量。",
    },
    "DESERT_EAGLE": {
        "name": "沙漠之鹰",
        "category": "手枪",
        "description": "极高伤害的手枪，后坐力巨大。",
        "stats": {"damage": "70", "fire_rate": "慢", "range": "中", "ammo": "7"},
        "rarity": "史诗",
        "lore": "手枪中的王者，只有最强壮的人才能驾驭它的后坐力。",
    },
    # === 冲锋枪 ===
    "SMG": {
        "name": "冲锋枪",
        "category": "冲锋枪",
        "description": "高射速的武器，适合近距离战斗。",
        "stats": {"damage": "12", "fire_rate": "极快", "range": "短", "ammo": "30"},
        "rarity": "普通",
        "lore": "近距离战斗的利器，子弹倾泻如雨。",
    },
    "UMP45": {
        "name": "UMP45",
        "category": "冲锋枪",
        "description": "平衡的冲锋枪，伤害和射速都不错。",
        "stats": {"damage": "18", "fire_rate": "快", "range": "中", "ammo": "25"},
        "rarity": "稀有",
        "lore": "特种部队常用的冲锋枪，性能可靠。",
    },
    "P90": {
        "name": "P90",
        "category": "冲锋枪",
        "description": "大容量弹匣的冲锋枪，持续火力强。",
        "stats": {"damage": "15", "fire_rate": "极快", "range": "中", "ammo": "50"},
        "rarity": "史诗",
        "lore": "独特的外形设计，50发弹匣让你不用担心弹药耗尽。",
    },
    # === 步枪 ===
    "RIFLE": {
        "name": "突击步枪",
        "category": "步枪",
        "description": "全能的步枪，适合各种距离的战斗。",
        "stats": {"damage": "25", "fire_rate": "快", "range": "远", "ammo": "30"},
        "rarity": "普通",
        "lore": "最经典的突击步枪，是幸存者的主力武器。",
    },
    "AK47": {
        "name": "AK-47",
        "category": "步枪",
        "description": "高伤害的步枪，后坐力较大。",
        "stats": {"damage": "35", "fire_rate": "中", "range": "远", "ammo": "30"},
        "rarity": "稀有",
        "lore": "世界上最著名的步枪，简单可靠，威力巨大。",
    },
    "M4A1": {
        "name": "M4A1",
        "category": "步枪",
        "description": "精准的步枪，后坐力小，射速快。",
        "stats": {"damage": "28", "fire_rate": "快", "range": "远", "ammo": "30"},
        "rarity": "稀有",
        "lore": "美军制式步枪，精准度极高。",
    },
    "SCAR": {
        "name": "SCAR",
        "category": "步枪",
        "description": "高级步枪，平衡了伤害、射速和精准度。",
        "stats": {"damage": "40", "fire_rate": "快", "range": "极远", "ammo": "25"},
        "rarity": "史诗",
        "lore": "特种部队的专用步枪，性能卓越。",
    },
    # === 狙击枪 ===
    "SNIPER": {
        "name": "狙击步枪",
        "category": "狙击枪",
        "description": "极高伤害的远程武器，适合远距离精确打击。",
        "stats": {"damage": "100", "fire_rate": "极慢", "range": "极远", "ammo": "5"},
        "rarity": "稀有",
        "lore": "一枪爆头的快感，只有狙击手才能体会。",
    },
    "AWP": {
        "name": "AWM",
        "category": "狙击枪",
        "description": "传奇狙击枪 AWM：射速更快、弹夹扩容至10发，射程与穿透大幅提升，拖动蓄力显示弹道、松开开火。",
        "stats": {"damage": "420", "fire_rate": "快", "range": "极远", "ammo": "10"},
        "rarity": "史诗",
        "lore": "狙击枪中的王者，每一发子弹都是一次审判；握紧枪身，弹道已为你标定。",
    },
    # === 霰弹枪 ===
    "SHOTGUN": {
        "name": "霰弹枪",
        "category": "霰弹枪",
        "description": "近距离伤害极高的武器，一发多弹。",
        "stats": {"damage": "60", "fire_rate": "慢", "range": "短", "ammo": "6"},
        "rarity": "普通",
        "lore": "近距离战斗的王者，没有什么能扛住一发霰弹。",
    },
    "DOUBLE_BARREL": {
        "name": "双管猎枪",
        "category": "霰弹枪",
        "description": "双管霰弹枪，能够同时发射两发霰弹。",
        "stats": {"damage": "100", "fire_rate": "极慢", "range": "短", "ammo": "2"},
        "rarity": "稀有",
        "lore": "经典的双管猎枪，两发下去，神仙难救。",
    },
    "AA12": {
        "name": "AA-12",
        "category": "霰弹枪",
        "description": "全自动霰弹枪，近距离火力压制利器。",
        "stats": {"damage": "50", "fire_rate": "极快", "range": "短", "ammo": "20"},
        "rarity": "史诗",
        "lore": "全自动霰弹枪，近距离就是一场屠杀。",
    },
    # === 重武器 ===
    "LMG": {
        "name": "轻机枪",
        "category": "重武器",
        "description": "大容量弹匣的机枪，持续火力压制。",
        "stats": {"damage": "30", "fire_rate": "极快", "range": "远", "ammo": "100"},
        "rarity": "稀有",
        "lore": "火力压制的首选，100发子弹让你尽情扫射。",
    },
    "ROCKET_LAUNCHER": {
        "name": "火箭筒",
        "category": "重武器",
        "description": "范围伤害武器，能够摧毁成群的僵尸。",
        "stats": {"damage": "200", "fire_rate": "极慢", "range": "远", "ammo": "3"},
        "rarity": "史诗",
        "lore": "范围伤害的终极武器，一发火箭弹，一片清净。",
    },
    "MINIGUN": {
        "name": "加特林",
        "category": "重武器",
        "description": "极高射速的重机枪，需要预热。",
        "stats": {"damage": "20", "fire_rate": "极快", "range": "远", "ammo": "200"},
        "rarity": "传说",
        "lore": "旋转的枪管，倾泻的子弹，这就是加特林的浪漫。",
    },
    # === 特殊武器 ===
    "FLAMETHROWER": {
        "name": "火焰喷射器",
        "category": "特殊",
        "description": "持续喷射火焰的武器，造成范围持续伤害。",
        "stats": {"damage": "15", "fire_rate": "持续", "range": "中", "ammo": "燃料"},
        "rarity": "稀有",
        "lore": "用火净化一切，僵尸也怕火。",
    },
    "CROSSBOW": {
        "name": "弩",
        "category": "特殊",
        "description": "静音的远程武器，箭矢可以回收。",
        "stats": {"damage": "80", "fire_rate": "慢", "range": "远", "ammo": "10"},
        "rarity": "稀有",
        "lore": "无声的杀手，弩箭可以回收，是资源匮乏时的最佳选择。",
    },
    "RAILGUN": {
        "name": "电磁轨道炮",
        "category": "特殊",
        "description": "高科技武器，能够发射高速弹丸穿透多个目标。",
        "stats": {"damage": "120", "fire_rate": "慢", "range": "极远", "ammo": "8"},
        "rarity": "传说",
        "lore": "未来科技的结晶，电磁加速的弹丸能够穿透一切。",
    },
    "PLASMA_SNIPER": {
        "name": "弑星者",
        "category": "特殊",
        "description": "传说级等离子狙击步枪。弹丸被加速到接近光速，无视一切掩体；单发足以抹掉一条直线上的尸群。",
        "stats": {"damage": "420", "fire_rate": "与AWM相近", "range": "全图", "ammo": "20"},
        "rarity": "传说",
        "lore": "「弑星者」的线圈每次充能都会让周围的空气发出臭氧味。开过三枪的人说，那不是枪声，是有人把星星摁灭了。",
    },
    # === 投掷物 ===
    "GRENADE": {
        "name": "手雷",
        "category": "投掷物",
        "description": "投掷后爆炸的武器，造成范围伤害。",
        "stats": {"damage": "100", "fire_rate": "慢", "range": "中", "ammo": "5"},
        "rarity": "普通",
        "lore": "最经典的投掷武器，拉环，投掷，然后听响。",
    },
    "MOLOTOV": {
        "name": "燃烧瓶",
        "category": "投掷物",
        "description": "投掷后产生燃烧区域，持续造成伤害。",
        "stats": {"damage": "50", "fire_rate": "慢", "range": "中", "ammo": "5"},
        "rarity": "普通",
        "lore": "简易的燃烧武器，玻璃瓶加汽油，就是这么简单。",
    },
    "SMOKE_GRENADE": {
        "name": "烟雾弹",
        "category": "投掷物",
        "description": "产生烟雾区域，遮挡视线。",
        "stats": {"damage": "0", "fire_rate": "慢", "range": "中", "ammo": "3"},
        "rarity": "稀有",
        "lore": "战术撤退的好帮手，烟雾中僵尸会失去目标。",
    },
    # === 重武器补充 ===
    "MACHINE_GUN": {
        "name": "机枪",
        "category": "重武器",
        "description": "高射速压制武器，适合对付成群尸潮。",
        "stats": {"damage": "18", "fire_rate": "极快", "range": "中远", "ammo": "100"},
        "rarity": "稀有",
        "lore": "100发弹链让它成为尸潮清道夫，子弹倾泻如暴雨。",
    },
    # === 特殊武器补充 ===
    "GRENADE_LAUNCHER": {
        "name": "榴弹发射器",
        "category": "特殊",
        "description": "抛物线榴弹，可越过障碍物造成范围爆炸。",
        "stats": {"damage": "70", "fire_rate": "慢", "range": "中远", "ammo": "6"},
        "rarity": "史诗",
        "lore": "曲射的火力点，绕过掩体让躲藏的僵尸无处可逃。",
    },
    "PLASMA_RIFLE": {
        "name": "等离子步枪",
        "category": "特殊",
        "description": "发射高能等离子弹，穿透并持续灼烧敌人。",
        "stats": {"damage": "60", "fire_rate": "快", "range": "远", "ammo": "60"},
        "rarity": "史诗",
        "lore": "未来科技的武器，等离子弹头能撕裂护甲并留下灼烧的余烬。",
    },
    # === 狙击枪补充 ===
    "SEMI_AUTO_SNIPER": {
        "name": "连狙",
        "category": "狙击枪",
        "description": "半自动狙击步枪，高射速高精度，适合连续收割敌人。",
        "stats": {"damage": "65", "fire_rate": "快", "range": "极远", "ammo": "10"},
        "rarity": "稀有",
        "lore": "放弃了一枪毙命的执念，换来连续点射的火力，是战场多面手的最爱。",
    },
}

# ============================================================
# 图鉴分类
# ============================================================
MONSTER_CATEGORIES = ["全部", "基础", "远程", "特殊", "精英", "Boss"]  # v2.9.17：取消「新增」，按剧情并入既有类别
WEAPON_CATEGORIES = ["全部", "近战", "手枪", "冲锋枪", "步枪", "狙击枪", "霰弹枪", "重武器", "特殊", "投掷物"]

# 稀有度颜色
RARITY_COLORS = {
    "普通": (200, 200, 200),
    "稀有": (100, 150, 255),
    "史诗": (180, 100, 255),
    "传说": (255, 200, 50),
}

# 威胁等级颜色
THREAT_COLORS = {
    "低": (100, 255, 100),
    "中": (255, 255, 100),
    "高": (255, 150, 50),
    "极高": (255, 80, 80),
    "Boss": (200, 50, 255),
}


def get_monster_by_category(category):
    """根据分类获取怪物列表"""
    if category == "全部":
        return list(MONSTER_CODEX.keys())
    return [k for k, v in MONSTER_CODEX.items() if v["category"] == category]


def get_weapon_by_category(category):
    """根据分类获取武器列表"""
    if category == "全部":
        return list(WEAPON_CODEX.keys())
    return [k for k, v in WEAPON_CODEX.items() if v["category"] == category]


# ========== 图鉴解锁状态管理 ==========


class CodexUnlockManager:
    """图鉴解锁管理器 - 跟踪已解锁的怪物和武器
    
    特性：
    - 使用绝对路径保存，确保无论从哪个目录运行都能正确读写
    - 每次解锁立即保存，非正常退出也不会丢失
    - 原子写入（先写临时文件再重命名），防止写入中断导致文件损坏
    """

    def __init__(self):
        self.unlocked_monsters = set()
        self.unlocked_weapons = set()
        self._save_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "codex_unlocks.json")
        self._load_unlocks()

    def _load_unlocks(self):
        """从存档加载解锁状态"""
        try:
            if os.path.exists(self._save_path):
                with open(self._save_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.unlocked_monsters = set(data.get('monsters', []))
                    self.unlocked_weapons = set(data.get('weapons', []))
        except Exception:
            pass

    def save_unlocks(self):
        """保存解锁状态到文件（原子写入，防止损坏）"""
        try:
            data = {
                'monsters': sorted(list(self.unlocked_monsters)),
                'weapons': sorted(list(self.unlocked_weapons))
            }
            # 先写临时文件，再原子重命名
            tmp_path = self._save_path + ".tmp"
            with open(tmp_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self._save_path)
        except Exception:
            pass

    def unlock_monster(self, monster_id):
        """解锁怪物图鉴（立即保存）"""
        if monster_id and monster_id not in self.unlocked_monsters:
            self.unlocked_monsters.add(monster_id)
            self.save_unlocks()
            return True
        return False

    def unlock_weapon(self, weapon_id):
        """解锁武器图鉴（立即保存）"""
        if weapon_id and weapon_id not in self.unlocked_weapons:
            self.unlocked_weapons.add(weapon_id)
            self.save_unlocks()
            return True
        return False

    def is_monster_unlocked(self, monster_id):
        """检查怪物是否已解锁"""
        return monster_id in self.unlocked_monsters

    def is_weapon_unlocked(self, weapon_id):
        """检查武器是否已解锁"""
        return weapon_id in self.unlocked_weapons

    def get_unlocked_monsters(self):
        """获取所有已解锁的怪物ID"""
        return list(self.unlocked_monsters)

    def get_unlocked_weapons(self):
        """获取所有已解锁的武器ID"""
        return list(self.unlocked_weapons)

# 全局图鉴解锁管理器
codex_unlock_manager = CodexUnlockManager()

# ======================================================================
# v2.8.8 双子 Boss 图鉴
# ======================================================================
TWIN_BOSS_CODEX = {
}


def get_twin_boss_entry(name):
    """按名字取双子 Boss 图鉴条目"""
    return TWIN_BOSS_CODEX.get(str(name))


# ======================================================================
# v2.9.2：把双子 Boss **真正并入** MONSTER_CODEX
# 此前 TWIN_BOSS_CODEX 是独立字典，图鉴页面只遍历 MONSTER_CODEX，
# 所以图鉴里根本看不到郑某/惠某。
# ======================================================================
def _merge_twin_into_monster_codex():
    for _k, _v in (TWIN_BOSS_CODEX or {}).items():
        if _k in MONSTER_CODEX:
            continue
        _entry = dict(_v or {})
        _entry.setdefault("category", "BOSS")
        _entry.setdefault("name", _k)
        _entry.setdefault("hp", "—")
        _entry.setdefault("damage", "—")
        _entry.setdefault("speed", "—")
        _entry.setdefault("title", _entry.get("title", "双子 Boss"))
        _entry.setdefault("desc", _entry.get("desc", ""))
        MONSTER_CODEX[_k] = _entry
    return len(TWIN_BOSS_CODEX or {})


_MERGED_TWIN_COUNT = _merge_twin_into_monster_codex()
