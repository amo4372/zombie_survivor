# -*- coding: utf-8 -*-
"""v2.22.7 二进制剧情系统（.zsd）快速回归。

顺序脚本（非 pytest），不初始化 Game、不加载 pygame。
运行：
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 -u tests/smoke_v2227_story.py
"""
import io
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from story_engine import (  # noqa: E402
    Story, StoryNode, StoryAction, Choice, Ending,
    encode_story, decode_story, load_story_file,
    StoryPlayer, eval_condition, ConditionError,
    action_to_game_effect, choice_game_effects, MAGIC,
)
from tools.zsd_compile import build_story, compile_file  # noqa: E402

PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  [OK] %s" % name)
    else:
        FAIL += 1
        print("  [FAIL] %s %s" % (name, ("-- " + str(detail)) if detail else ""))


def load_sample_json():
    import json
    p = os.path.join(ROOT, "story_source", "sample_intro.json")
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def main():
    print("== 1. 编译 / 二进制结构 ==")
    data = load_sample_json()
    story = build_story(data)
    check("静态校验通过", story.validate() == [], story.validate())
    blob = encode_story(story)
    check("魔数 ZSD1", blob[:4] == MAGIC, blob[:4])
    check("不是明文 JSON 开头", blob[0:1] != b"{")
    check("二进制含中文 UTF-8 文本", "门开了".encode("utf-8") in blob)

    # 落盘再读
    with tempfile.TemporaryDirectory() as td:
        zp = os.path.join(td, "s.zsd")
        with open(zp, "wb") as f:
            f.write(blob)
        rt = load_story_file(zp)
        check("落盘/读取节点数一致", len(rt.order) == len(story.order) == 10)
        check("结局数一致", len(rt.endings) == 4)

    print("== 2. 字段完整往返 ==")
    start = story.nodes["start"]
    rt_start = decode_story(blob).nodes["start"]
    check("说话人", rt_start.speaker == "向某")
    check("头像", rt_start.portrait == "xiang.png")
    check("语音", rt_start.audio == "start_01.ogg")
    check("BGM", rt_start.bgm == "ending")
    check("速度", abs(rt_start.speed - 26.0) < 1e-4)
    check("禁止跳过", rt_start.skip_allowed is False)
    check("文本", rt_start.text.startswith("门开了"))

    gate = decode_story(blob).nodes["gate"]
    check("跳动开关", gate.bounce is True)
    check("跳动幅度", abs(gate.bounce_amp - 8.0) < 1e-4)
    check("颜色", gate.color == (255, 96, 96), gate.color)
    check("特殊字体", gate.font == "custom.ttf")
    check("字号", gate.font_size == 26)
    check("速度42", abs(gate.speed - 42.0) < 1e-4)

    final = decode_story(blob).nodes["final"]
    check("最终节点4选项", len(final.choices) == 4)
    hive = final.choices[1]
    check("停火选项条件", "met_wang" in hive.condition and "trust_wang" in hive.condition)
    check("选项动作", hive.actions[0].kind == "set_flag" and hive.actions[0].key == "choice_hive")

    e = decode_story(blob).endings["broadcast_truth"]
    check("结局标题", e.title == "真相广播")
    check("结局成就", e.achievement == "truth_ending")
    check("结局动作", e.actions and e.actions[0].kind == "ending")

    print("== 3. 条件表达式 ==")
    check("and+not", eval_condition("flag:a and not flag:b", {"a": True, "b": False}) is True)
    check("and 短路为假", eval_condition("flag:a and flag:b", {"a": True, "b": False}) is False)
    check("or", eval_condition("flag:x or flag:y", {"x": False, "y": True}) is True)
    check("var 数值比较 >", eval_condition("var:vaccine >= 2", {}, {"vaccine": 3}) is True)
    check("var 数值比较 <", eval_condition("var:vaccine < 2", {}, {"vaccine": 1}) is True)
    check("裸标志名", eval_condition("met_wang", {"met_wang": True}) is True)
    check("空表达式恒真", eval_condition("", {}) is True)
    check("括号优先级", eval_condition("(flag:a or flag:b) and flag:c",
                                       {"a": True, "b": False, "c": True}) is True)
    raised = False
    try:
        eval_condition("flag:a >", {})
    except ConditionError:
        raised = True
    check("非法表达式抛错", raised)

    print("== 4. 打字机 / 推进 ==")
    p = StoryPlayer(story)
    p.start("start")
    check("起始节点", p.current_id == "start")
    check("初始未显示文字", p.visible_text == "")
    p.update(0.1)  # 26 字/秒 *0.1 = 2.6 字
    check("打字机逐字出现", 1 <= len(p.visible_text) <= 3, len(p.visible_text))
    p.complete_text()
    check("补全全文", p.text_complete and len(p.visible_text) == len(start.text))
    p.advance()  # start -> ask
    check("推进到 ask", p.current_id == "ask")
    check("ask 有3个可选", len(p.available_choices()) == 3)

    print("== 5. 中途结局（不依赖最后一问）==")
    endings_hit = []
    p2 = StoryPlayer(story, hooks={"on_ending": lambda en: endings_hit.append(en.id)})
    p2.start("start")
    p2.complete_text(); p2.advance()      # -> ask
    p2.choose(2)                        # 直接广播 -> end_truth
    check("选项直达结局尾声节点", p2.current_id == "end_truth")
    check("尚未结算（先看尾声）", p2.finished is False)
    p2.complete_text(); p2.advance()
    check("尾声后结算", p2.finished is True and p2.ending_id == "broadcast_truth")
    check("on_ending 回调", endings_hit == ["broadcast_truth"], endings_hit)

    print("== 6. 条件选项过滤 + 标志/变量 ==")
    p3 = StoryPlayer(story)
    p3.start("start")
    p3.complete_text(); p3.advance()    # ask
    p3.choose(0)                       # 听王某 -> wang, met_wang
    check("设置 met_wang", p3.flags.get("met_wang") is True)
    p3.choose(0)                       # 信任 -> gate, trust_wang
    check("设置 trust_wang", p3.flags.get("trust_wang") is True)
    p3.complete_text(); p3.advance()    # gate -> final
    check("到达 final", p3.current_id == "final")
    avail = [c.text for c in p3.available_choices()]
    check("停火选项因标志出现", any("停火" in t for t in avail), avail)
    check("销毁选项因无档案被隐藏", not any("销毁档案" in t for t in avail), avail)
    check("剩余3项", len(avail) == 3, avail)
    # 选净化（索引2：广播/停火/净化）
    p3.choose(2)
    check("净化进入 end_purge", p3.current_id == "end_purge")
    p3.complete_text(); p3.advance()
    check("净化结局结算", p3.ending_id == "purge_order")

    # 档案路线：拿到样本 + 变量
    p4 = StoryPlayer(story)
    p4.start("start"); p4.complete_text(); p4.advance()
    p4.choose(1)                        # 查档案 -> archive, saw_archive
    p4.choose(0)                        # 带走样本 -> gate, vaccine+1
    check("has_sample", p4.flags.get("has_sample") is True)
    check("vaccine=1", p4.vars.get("vaccine") == 1.0, p4.vars)
    p4.complete_text(); p4.advance()    # gate -> final
    avail4 = [c.text for c in p4.available_choices()]
    check("档案路线解锁销毁选项", any("销毁档案" in t for t in avail4), avail4)

    print("== 7. 跳过规则 ==")
    p5 = StoryPlayer(story)
    p5.start("start")
    check("禁跳节点 skip_scene 被拒", p5.skip_scene() is False)
    check("仍停留在 start", p5.current_id == "start")

    # 自建一个允许跳过的线性小剧情
    lin = Story(meta={"start": "a", "default_speed": 30})
    lin.nodes["a"] = StoryNode(id="a", text="第一句", next="b", skip_allowed=True)
    lin.nodes["b"] = StoryNode(id="b", text="第二句", next="", skip_allowed=True)
    lin.order = ["a", "b"]
    p6 = StoryPlayer(lin)
    p6.start()
    check("允许跳过的线性剧情可跳完", p6.skip_scene() is True and p6.finished)

    print("== 8. 跳动偏移 ==")
    p7 = StoryPlayer(story)
    p7.start("gate")
    p7.elapsed = 0.25
    check("跳动节点有偏移", abs(p7.bounce_offset()) > 0.1, p7.bounce_offset())
    p7.start("start")
    check("非跳动节点偏移为0", p7.bounce_offset() == 0.0)

    print("== 9. 存档往返 ==")
    p8 = StoryPlayer(story)
    p8.start("start"); p8.complete_text(); p8.advance(); p8.choose(0)
    state = p8.to_state()
    check("存档含当前节点", state["current"] == "wang")
    check("存档含标志", state["flags"].get("met_wang") is True)
    p9 = StoryPlayer(story, state=state)
    check("读档恢复节点", p9.current_id == "wang")
    check("读档恢复标志", p9.flags.get("met_wang") is True)
    check("读档默认显示全文", p9.text_complete)

    print("== 10. 游戏效果桥接 ==")
    check("heal 映射", action_to_game_effect(StoryAction("heal", num=50)) ==
          {"type": "heal", "value": 50.0})
    check("coin 映射", action_to_game_effect(StoryAction("coin", num=10))["type"] == "coin")
    check("info 映射", action_to_game_effect(StoryAction("info", text="提示"))["value"] == "提示")
    check("buff 映射", action_to_game_effect(StoryAction("buff", key="shield", num=8)) ==
          {"type": "buff", "value": "shield", "duration": 8.0})
    check("ending 映射", action_to_game_effect(StoryAction("ending", key="silence")) ==
          {"type": "ending", "value": "silence"})
    check("set_flag 不产生游戏效果", action_to_game_effect(StoryAction("set_flag", key="x")) is None)
    ch = story.nodes["archive"].choices[0]
    effs = choice_game_effects(ch)
    check("选项只桥接游戏效果(info)", [e["type"] for e in effs] == ["info"], effs)

    print("== 11. 编译器 CLI（临时目录）==")
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "in.json")
        dst = os.path.join(td, "out.zsd")
        with open(src, "w", encoding="utf-8") as f:
            import json
            json.dump(data, f, ensure_ascii=False)
        rc = compile_file(src, dst)
        check("compile_file 返回0", rc == 0)
        check("产物存在且为 zsd", os.path.exists(dst) and open(dst, "rb").read(4) == MAGIC)
        bad = os.path.join(td, "bad.json")
        with open(bad, "w", encoding="utf-8") as f:
            json.dump({"meta": {"start": "nope"}, "nodes": []}, f)
        check("坏剧情编译失败", compile_file(bad, os.path.join(td, "b.zsd")) == 1)

    print("== 12. 发布打包卫生 ==")
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "build_release", os.path.join(ROOT, "build_release.py"))
    br = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(br)
    check("story_engine 进 ESSENTIAL_DIRS", "story_engine" in br.ESSENTIAL_DIRS)
    check("根 README.md 被排除", br.should_exclude("README.md") is True)
    check("内部 md 被排除", br.should_exclude("docs/STORY_ZSD_FORMAT.md") is True)
    check("assets 版权 md 保留", br.should_exclude("assets/audio_credits.md") is False)
    check("assets 占位 README.txt 排除",
          br.should_exclude("assets/images/README.txt") is True)
    check(".zsd 剧情资源保留", br.should_exclude("assets/story/sample_intro.zsd") is False)
    check("twin_boss.py 移出白名单", "twin_boss.py" not in br.ESSENTIAL_FILES)

    # Windows 绿色版清理规则：内部文档/剧情源剔除，运行时剧情包与 .zsd 保留
    cp_spec = importlib.util.spec_from_file_location(
        "clean_payload", os.path.join(ROOT, "packaging", "win-portable", "clean_payload.py"))
    cp = importlib.util.module_from_spec(cp_spec)
    cp_spec.loader.exec_module(cp)
    check("Win包剔除 docs 设计文档", cp.is_internal("docs/STORY_ZSD_FORMAT.md") is True)
    check("Win包剔除 docs HTML 日志", cp.is_internal("docs/changelog/x.html") is True)
    check("Win包剔除 story_source 源", cp.is_internal("story_source/sample_intro.json") is True)
    check("Win包保留 story_engine 运行时", cp.is_internal("story_engine/player.py") is False)
    check("Win包保留 .zsd 资源", cp.is_internal("assets/story/sample_intro.zsd") is False)
    check("Win包保留运行说明 txt", cp.is_internal("README-运行说明.txt") is False)

    print("== 13. 随包二进制存在 ==")
    shipped = os.path.join(ROOT, "assets", "story", "sample_intro.zsd")
    check("assets/story/sample_intro.zsd 已编译",
          os.path.exists(shipped) and open(shipped, "rb").read(4) == MAGIC)

    print("\n================ 结果 ================")
    print("通过 %d 项，失败 %d 项" % (PASS, FAIL))
    print("=====================================")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
