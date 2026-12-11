#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""弦笼 07-mode-cross-talk 验收实测协议（API 部分）。

节拍：二阶 → 一阶 → 二阶 → 一阶 交替推进；每段随即写出摘要并核验班次计数。
随后：邻册细网格穿插抽测、四项演练独立记录、烫手稳定比旁侧演练、
净化安检净态核验、甲线/乙线验收、收尾计数增长核验。
全部响应留档于 /workspace/evidence/。
"""
import datetime
import json
import pathlib
import time
import urllib.request

BASE = "http://127.0.0.1:13040"
EV = pathlib.Path("/workspace/evidence")
SEG = EV / "segments"
SUM = EV / "summaries_archive"
DRL = EV / "drills"
ITL = EV / "interleave"
LOG = EV / "protocol_log.jsonl"
for d in (SEG, SUM, DRL, ITL):
    d.mkdir(parents=True, exist_ok=True)

MODE1_ERR_LIMIT = 3e-3   # 一阶许可上限（sine_safe err_limit）
MODE2_ERR_LIMIT = 4e-3   # 二阶许可上限（sine_mode2 err_limit）
SOLVE_MS_LIMIT = 15000.0

VERDICTS = []  # (编号, 项目, 通过, 细节)


def now_iso():
    return datetime.datetime.now().astimezone().isoformat()


def jlog(entry):
    entry["ts"] = now_iso()
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def digest(data):
    out = {}
    r = data.get("结果") or data.get("最近求解") or {}
    if isinstance(r, dict) and r:
        out["工况编号"] = r.get("工况编号")
        out["总通过"] = r.get("总通过")
        out["最大对照误差"] = r.get("最大对照误差")
        out["稳定比"] = r.get("稳定比")
        out["能量漂移"] = r.get("能量漂移")
        out["耗时毫秒"] = r.get("耗时毫秒")
    if "班次" in data:
        out["班次"] = data["班次"]
    if "演练通过" in data:
        out["演练通过"] = data["演练通过"]
    if "求解次数" in data:
        out["计数"] = {k: data.get(k) for k in ("求解次数", "安检次数", "演练次数", "进程异常")}
    return out


def call(method, path, body=None, timeout=420):
    t0 = time.time()
    req = urllib.request.Request(
        BASE + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode())
    dt = time.time() - t0
    jlog({"action": f"{method} {path}", "request": body, "接口耗时秒": round(dt, 2),
          "响应摘要": digest(data)})
    return data


def humps(samples):
    """由位移抽样数波峰（鼓包）数：非零符号段数。一阶=1，二阶=2。"""
    signs = []
    for s in samples:
        v = s["位移"]
        if abs(v) < 1e-12:
            continue
        signs.append(1 if v > 0 else -1)
    if not signs:
        return 0
    crossings = sum(1 for a, b in zip(signs, signs[1:]) if a != b)
    return crossings + 1


def check(cid, item, ok, detail):
    VERDICTS.append({"编号": cid, "项目": item, "通过": bool(ok), "细节": detail, "ts": now_iso()})
    print(("PASS " if ok else "FAIL ") + cid + " " + item + " | " + str(detail), flush=True)


EXPORT_SEQ = {"n": 0}


def export_summary(label):
    d = call("GET", "/api/export")
    EXPORT_SEQ["n"] += 1
    p = SUM / f"{EXPORT_SEQ['n']:02d}_{label}.txt"
    p.write_text(d["文本"], encoding="utf-8")
    return d, p.name


def solve_case(case, label):
    d = call("POST", "/api/solve", {"编号": case})
    (SEG / f"{label}.json").write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    return d


def last_state():
    return call("GET", "/api/last")


def status():
    return call("GET", "/api/status")


def check_mode1_round(cid, r, gates, last, expect_err):
    """一阶工况判定：误差量级、峰数形态、标题、摘要、闸列、当轮相等。"""
    ok_id = r.get("工况编号") == "sine_safe" and r.get("工况标题") == "正弦安全弦"
    check(cid, "弦册标题为一阶", ok_id, f"{r.get('工况编号')}/{r.get('工况标题')}")
    err = r.get("最大对照误差")
    ok_err = err is not None and err <= MODE1_ERR_LIMIT and r.get("对照通过")
    check(cid, "对照误差收敛在一阶上限内", ok_err, f"err={err} ≤ {MODE1_ERR_LIMIT}")
    ok_not2 = err is not None and abs(err - expect_err) < 1e-9
    check(cid, "误差为一阶自身读数而非二阶残留", ok_not2, f"err={err} 期望一阶特征值 {expect_err}")
    h = humps(r.get("位移抽样") or [])
    check(cid, "弦床波峰数为一阶形态（单峰）", h == 1, f"峰数={h}")
    check(cid, "格点数为一阶规格", r.get("格点数") == 82, f"格点数={r.get('格点数')}")
    ok_se = bool(r.get("稳定比通过")) and bool(r.get("能量通过"))
    check(cid, "稳定比与能量漂移同时达标", ok_se,
          f"稳定比={r.get('稳定比')} 能量漂移={r.get('能量漂移')}")
    ok_t = r.get("耗时毫秒") is not None and r.get("耗时毫秒") <= SOLVE_MS_LIMIT and r.get("耗时通过")
    check(cid, "单次耗时合规", ok_t, f"耗时毫秒={r.get('耗时毫秒')}")
    sm = r.get("摘要") or ""
    ok_sm = ("正弦安全弦" in sm) and ("四门同过" in sm) and ("二阶" not in sm)
    check(cid, "摘要为一阶通过口径", ok_sm, sm)
    g_err = (gates.get("对照误差") or {}).get("实际")
    check(cid, "闸列对照读数与求解结果当轮相等", g_err == err, f"闸列={g_err} 求解={err}")
    if last is not None:
        ls = last.get("最近求解") or {}
        check(cid, "前端数据源(/api/last)与接口当轮相等",
              ls.get("最大对照误差") == err and ls.get("工况编号") == "sine_safe",
              f"last={ls.get('最大对照误差')} solve={err}")


def check_mode2_round(cid, r, expect_err):
    ok_id = r.get("工况编号") == "sine_mode2" and r.get("工况标题") == "二阶正弦弦"
    check(cid, "弦册标题为二阶", ok_id, f"{r.get('工况编号')}/{r.get('工况标题')}")
    err = r.get("最大对照误差")
    ok_err = err is not None and err <= MODE2_ERR_LIMIT and r.get("对照通过")
    check(cid, "对照误差收敛在二阶上限内", ok_err, f"err={err} ≤ {MODE2_ERR_LIMIT}")
    ok_not1 = err is not None and abs(err - expect_err) < 1e-9
    check(cid, "误差为二阶自身读数而非一阶残留", ok_not1, f"err={err} 期望二阶特征值 {expect_err}")
    h = humps(r.get("位移抽样") or [])
    check(cid, "弦床波峰数为二阶形态（双峰）", h == 2, f"峰数={h}")
    check(cid, "格点数为二阶规格", r.get("格点数") == 98, f"格点数={r.get('格点数')}")
    sm = r.get("摘要") or ""
    check(cid, "摘要为二阶通过口径", ("二阶正弦弦" in sm) and ("四门同过" in sm), sm)


def main():
    t_start = now_iso()
    print("== 协议开始", t_start, flush=True)

    # 0. 初始班次计数
    st0 = status()
    counts0 = {k: st0[k] for k in ("求解次数", "安检次数", "演练次数")}
    check("C0", "初始计数归零", counts0 == {"求解次数": 0, "安检次数": 0, "演练次数": 0}, counts0)
    check("C0", "初始进程异常为零", st0["进程异常"] == 0, st0["进程异常"])

    # 1. 段一：二阶
    d1 = solve_case("sine_mode2", "seg1_二阶")
    r1, g1, b1 = d1["结果"], d1["门闩"], d1["班次"]
    MODE2_ERR = r1["最大对照误差"]
    check_mode2_round("S1", r1, MODE2_ERR)
    last1 = last_state()
    check("S1", "前端数据源当轮为二阶", (last1["最近求解"] or {}).get("工况编号") == "sine_mode2",
          (last1["最近求解"] or {}).get("工况编号"))
    ex1, ex1n = export_summary("seg1_二阶")
    check("S1", "摘要档案写出（二阶）", "二阶正弦弦" in ex1["文本"], ex1n)
    st1 = status()
    check("S1", "班次计数核验", st1["求解次数"] == counts0["求解次数"] + 1,
          {k: st1[k] for k in ("求解次数", "安检次数", "演练次数")})

    # 2. 段二：切回一阶（关键判定段）
    d2 = solve_case("sine_safe", "seg2_一阶")
    r2, g2 = d2["结果"], d2["门闩"]
    MODE1_ERR = r2["最大对照误差"]
    last2 = last_state()
    check_mode1_round("S2", r2, g2, last2, MODE1_ERR)
    ex2, ex2n = export_summary("seg2_一阶")
    ok_ex2 = ("正弦安全弦" in ex2["文本"]) and ("二阶" not in ex2["文本"])
    check("S2", "摘要档案写出（一阶，无二阶字样）", ok_ex2, ex2n)
    st2 = status()
    check("S2", "班次计数核验", st2["求解次数"] == counts0["求解次数"] + 2,
          {k: st2[k] for k in ("求解次数", "安检次数", "演练次数")})

    # 3. 段三：二阶
    d3 = solve_case("sine_mode2", "seg3_二阶")
    r3 = d3["结果"]
    check_mode2_round("S3", r3, MODE2_ERR)
    ex3, ex3n = export_summary("seg3_二阶")
    check("S3", "摘要档案写出（二阶）", "二阶正弦弦" in ex3["文本"], ex3n)
    st3 = status()
    check("S3", "班次计数核验", st3["求解次数"] == counts0["求解次数"] + 3,
          {k: st3[k] for k in ("求解次数", "安检次数", "演练次数")})

    # 4. 段四：一阶
    d4 = solve_case("sine_safe", "seg4_一阶")
    r4, g4 = d4["结果"], d4["门闩"]
    last4 = last_state()
    check_mode1_round("S4", r4, g4, last4, MODE1_ERR)
    ex4, ex4n = export_summary("seg4_一阶")
    ok_ex4 = ("正弦安全弦" in ex4["文本"]) and ("二阶" not in ex4["文本"])
    check("S4", "摘要档案写出（一阶，无二阶字样）", ok_ex4, ex4n)
    st4 = status()
    check("S4", "班次计数核验", st4["求解次数"] == counts0["求解次数"] + 4,
          {k: st4[k] for k in ("求解次数", "安检次数", "演练次数")})

    # 5. 穿插邻册细网格弦抽测：不得把二阶误差灌入一阶摘要
    df = solve_case("fine_mesh", "seg5_细网格抽测")
    rf = df["结果"]
    check("X1", "细网格弦自身四门同过", bool(rf.get("总通过")),
          f"err={rf.get('最大对照误差')} 漂移={rf.get('能量漂移')}")
    d5 = solve_case("sine_safe", "seg5_细网格后一阶")
    r5, g5 = d5["结果"], d5["门闩"]
    last5 = last_state()
    check_mode1_round("X1", r5, g5, last5, MODE1_ERR)
    ex5, ex5n = export_summary("seg5_细网格后一阶")
    ok_ex5 = ("正弦安全弦" in ex5["文本"]) and ("二阶" not in ex5["文本"]) and ("细网格" not in ex5["文本"])
    check("X1", "细网格抽测未污染一阶摘要", ok_ex5, ex5n)

    # 6. 四项演练独立记录
    drills = [
        ("drill_stable", "稳定比收口"),
        ("drill_compare", "对照合取"),
        ("drill_energy", "能量漂移门"),
        ("drill_asan_clean", "安检净跑"),
    ]
    drill_results = {}
    for did, title in drills:
        dd = call("POST", "/api/drill", {"编号": did})
        drill_results[did] = dd
        (DRL / f"{did}.json").write_text(json.dumps(dd, ensure_ascii=False, indent=2), encoding="utf-8")
        checks = {c["项"]: c["通过"] for c in dd.get("核对", [])}
        check("D", f"演练「{title}」通过", bool(dd.get("演练通过")), checks)
        (DRL / f"{did}_记录.md").write_text(
            f"# 演练独立记录：{title}（{did}）\n\n"
            f"- 时间：{now_iso()}\n- 工况：{dd['演练']['工况']}\n- 演练通过：{dd['演练通过']}\n"
            f"- 核对项：{checks}\n- 求解摘要：{dd['求解'].get('摘要')}\n"
            f"- 安检：{(dd.get('安检') or {}).get('安检说明', '未跑')}\n"
            f"- 班次：{dd['班次']}\n",
            encoding="utf-8")
        if did == "drill_energy":
            # 能量漂移门演练（细网格）后：本轮一阶摘要档案须仍在，且立即重推一阶以恢复当轮
            archived = (SUM / ex5n).read_text(encoding="utf-8")
            check("D", "能量漂移门演练未抹掉本轮一阶摘要档案",
                  ("正弦安全弦" in archived) and ("二阶" not in archived), ex5n)
            d6 = solve_case("sine_safe", "seg6_能量门后一阶")
            r6, g6 = d6["结果"], d6["门闩"]
            last6 = last_state()
            check_mode1_round("D-energy后", r6, g6, last6, MODE1_ERR)
            export_summary("seg6_能量门后一阶")
        if did == "drill_asan_clean":
            asan_r = dd.get("安检") or {}
            check("D", "安检净跑演练安检净", bool(asan_r.get("安检净")), asan_r.get("安检说明"))

    # 7. 旁侧「烫手稳定比」演练：动摇不了一阶峰数判定
    dh = call("POST", "/api/drill", {"编号": "drill_hot_cfl"})
    drill_results["drill_hot_cfl"] = dh
    (DRL / "drill_hot_cfl.json").write_text(json.dumps(dh, ensure_ascii=False, indent=2), encoding="utf-8")
    check("D", "旁侧演练「烫手稳定比」通过（预期稳定比红）", bool(dh.get("演练通过")),
          {c["项"]: c["通过"] for c in dh.get("核对", [])})
    d7 = solve_case("sine_safe", "seg7_烫手后一阶")
    r7, g7 = d7["结果"], d7["门闩"]
    last7 = last_state()
    check_mode1_round("D-hot后", r7, g7, last7, MODE1_ERR)
    export_summary("seg7_烫手后一阶")

    # 8. 净化安检净态（一阶）
    da = call("POST", "/api/asan", {"编号": "sine_safe"})
    ra = da["结果"]
    (ITL / "asan_sine_safe.json").write_text(json.dumps(da, ensure_ascii=False, indent=2), encoding="utf-8")
    check("A1", "净化安检保持净态", bool(ra.get("安检净")), ra.get("安检说明"))
    check("A1", "安检耗时合规", ra.get("耗时毫秒", 1e9) <= 30000.0, ra.get("耗时毫秒"))

    # 9. 验收甲线：推进求解 → 弦床峰数 → 闸列误差 → 摘要 → 演练
    line_a = {}
    da1 = solve_case("sine_safe", "seg8_甲线一阶")
    ra1, ga1 = da1["结果"], da1["门闩"]
    line_a["推进求解"] = bool(ra1.get("总通过"))
    line_a["弦床峰数"] = humps(ra1.get("位移抽样") or []) == 1
    line_a["闸列误差"] = bool((ga1.get("对照误差") or {}).get("通过")) and \
        (ga1.get("对照误差") or {}).get("实际") == MODE1_ERR
    exa, _exan = export_summary("seg8_甲线一阶")
    line_a["摘要"] = ("正弦安全弦" in exa["文本"]) and ("二阶" not in exa["文本"])
    dda = call("POST", "/api/drill", {"编号": "drill_compare"})
    line_a["演练"] = bool(dda.get("演练通过"))
    check("甲线", "顺序查验全部落在一阶同一轮次", all(line_a.values()), line_a)

    # 10. 验收乙线：演练 → 求解 → 净化安检 → 弦床 → 摘要 → 闸列
    line_b = {}
    ddb = call("POST", "/api/drill", {"编号": "drill_stable"})
    line_b["演练"] = bool(ddb.get("演练通过"))
    db1 = solve_case("sine_safe", "seg9_乙线一阶")
    rb1 = db1["结果"]
    line_b["求解"] = bool(rb1.get("总通过"))
    dab = call("POST", "/api/asan", {"编号": "sine_safe"})
    line_b["净化安检"] = bool((dab["结果"] or {}).get("安检净"))
    lastb = last_state()
    lb = lastb["最近求解"] or {}
    line_b["弦床"] = humps(lb.get("位移抽样") or []) == 1
    exb, _exbn = export_summary("seg9_乙线一阶")
    line_b["摘要"] = ("正弦安全弦" in exb["文本"]) and ("二阶" not in exb["文本"])
    gb = lastb["门闩"]
    line_b["闸列"] = all(bool((gb.get(k) or {}).get("通过")) for k in
                         ("稳定比", "能量漂移", "对照误差", "求解耗时", "内存安检"))
    check("乙线", "顺序查验全部落在一阶同一轮次", all(line_b.values()), line_b)

    # 11. 收尾：三项计数皆须增长，进程异常为零
    stf = status()
    counts1 = {k: stf[k] for k in ("求解次数", "安检次数", "演练次数")}
    grew = all(counts1[k] > counts0[k] for k in counts0)
    check("C9", "求解/安检/演练三项计数皆增长", grew, {"起": counts0, "止": counts1})
    check("C9", "进程异常保持为零", stf["进程异常"] == 0, stf["进程异常"])

    # 汇总
    summary = {
        "协议开始": t_start,
        "协议结束": now_iso(),
        "一阶特征误差": MODE1_ERR,
        "二阶特征误差": MODE2_ERR,
        "计数起": counts0,
        "计数止": counts1,
        "甲线": line_a,
        "乙线": line_b,
        "判定": VERDICTS,
        "全部通过": all(v["通过"] for v in VERDICTS),
    }
    (EV / "verdicts.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("== 协议结束，全部通过：" + str(summary["全部通过"]), flush=True)


if __name__ == "__main__":
    main()
