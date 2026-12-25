#!/usr/bin/env python3
"""toy_maker_check.py — B站 Toy 构建产物的 SDK 接入与合规静态自查（toy-maker skill）

用法:
    python3 toy_maker_check.py <dist目录 | xxx.zip | index.html> [--json]

与官方 toy skill 的 toy_doctor.py 互补：这里重点查 SDK 用法与合规风险，
资源绝对路径 / hash 路由 / 封面 / contenthash / HTML 体积形态请交给 toy_doctor.py。

级别：ERROR = 发不出去或几乎必然出问题；WARN = 需要人看一眼（静态匹配，压缩产物里可能误判）。
退出码：有 ERROR 为 1，否则 0。零依赖。

规则对应：SDK 文档 2026-12-23 版（2026-12-25 核对）、官方 12.16 更新日志、发布页常见问题与开发最佳实践（2026-12-16 核对）。
"""
from __future__ import annotations

import json
import os
import re
import sys
import zipfile
from dataclasses import dataclass, field

ENTRY_LIMIT = 1024 * 1024
TEXT_EXT = {".html", ".htm", ".js", ".mjs", ".css", ".json"}
SKIP_PARTS = {"node_modules", ".git", "__MACOSX"}
# 发布页常见问题 / SDK 文档「构建与打包规范」公布的后缀白名单（2026-12-16 核对），其余文件发布时会被过滤。
# .map 在白名单里，但官方要求不要把 SourceMap 打进包，下面单独提醒。
WHITELIST_EXT = {".html", ".htm", ".css", ".js", ".json", ".wasm", ".webmanifest", ".map",
                 ".txt", ".data", ".md", ".csv", ".tsv", ".xml", ".lrc", ".ini", ".pdf",
                 ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".avif", ".ico",
                 ".woff2", ".woff", ".ttf", ".eot", ".otf",
                 ".mp3", ".wav", ".ogg", ".m4a", ".mp4", ".webm", ".mov",
                 ".atlas", ".ani", ".part", ".nani", ".unityweb", ".pck", ".sog", ".bin", ".dat", ".glb", ".hdr",
                 ".cconb", ".skel", ".dbbin", ".resj", ".resjson", ".csf", ".mix", ".hva", ".vxl"}
MEDIA_EXT = {".mp3", ".wav", ".ogg", ".m4a", ".mp4", ".webm", ".mov"}
FILES_SOFT_LIMIT = 2000    # 官方：常规项目数百个以内，重度项目也应 ≤2,000
FILES_HARD_LIMIT = 10000   # 官方：整包有效文件数超过 10,000 拒绝准入
IGNORED_NAMES = {".DS_Store", "Thumbs.db", "toy.yaml"}
ANALYTICS = re.compile(r"googletagmanager|google-analytics\.com|gtag\(|hm\.baidu\.com|_hmt\.push|cnzz\.com|umeng|"
                       r"sensorsdata|51\.la|clarity\.ms|plausible\.io|umami", re.I)
SDK_SRC = "s1.hdslb.com/bfs/seed/toy/app/sdk/toy-sdk.js"
SDK_METHODS = ("isSupport navigate saveImageToAlbum saveMediaToAlbum share getQrCode closeBrowser getUserProfile "
               "getIdentityToken getTribeeMembership "
               "getAuthorProfile getAuthorVideos getAuthorRelation getVideoUserActions setCloudStorage "
               "getCloudStorage removeCloudStorage setSharedStorage getSharedStorage removeSharedStorage "
               "submitScore getRankList getRankInfo getMyRank clearScore requestCamera requestMicrophone stopMedia "
               "onContainerChange getContainerState setContainerMode checkInputSafety "
               "sharePicture getAuthorVideoRange getAnnualReport getChargeUnlock openChargePanel onChargeUnlockChange "
               "onPlayerChange getPlayerState setPlayerState onPageClose llmChat").split()
APP_ONLY = ["saveImageToAlbum", "saveMediaToAlbum", "share", "sharePicture", "closeBrowser", "onContainerChange",
            "getContainerState", "setContainerMode", "onPlayerChange", "getPlayerState", "setPlayerState", "onPageClose"]
# 能批量 / 该缓存的存储与榜单接口：出现在循环里多半是写法问题
BATCHABLE = ["getCloudStorage", "setCloudStorage", "removeCloudStorage", "getSharedStorage", "setSharedStorage",
             "removeSharedStorage", "submitScore", "getRankList", "getRankInfo", "getMyRank"]
# SDK 文档「频率限制」列出的全部接口（按 Toy + 按玩家两层额度，超限 307044）
RATE_LIMITED = BATCHABLE + ["clearScore", "getChargeUnlock", "checkInputSafety", "getIdentityToken", "getTribeeMembership"]

THIRD_PARTY_LOGIN = re.compile(
    r"graph\.qq\.com|connect\.qq\.com|open\.weixin\.qq\.com|api\.weibo\.com/oauth|taptap\.(?:com|cn)|"
    r"accounts\.google\.com|appleid\.apple\.com|openauth\.alipay|github\.com/login/oauth", re.I)
PAYMENT = re.compile(r"afdian\.(?:net|com)|ifdian\.net|wxp://|qr\.alipay\.com|ko-fi\.com|patreon\.com|"
                     r"paypal\.(?:com|me)|buymeacoffee\.com", re.I)
ADS = re.compile(r"googlesyndication|doubleclick\.net|adsbygoogle|pangle|pglstatp|bytedance.*\bad\b|"
                 r"gdt\.qq\.com|qzs\.qq\.com/union|unityads|applovin|admob", re.I)
B23 = re.compile(r"\bb23\.tv/", re.I)
BILI_SCHEME = re.compile(r"bilibili://[A-Za-z]")
EXT_REQUEST = re.compile(r"""(?:\bfetch\(\s*|new\s+(?:WebSocket|EventSource)\(\s*|\.open\(\s*["'][A-Z]+["']\s*,\s*)["'`](?:https?|wss?)://([^/"'`\s?#$]+)""")
STORE_ALLOWED_HOSTS = re.compile(r"(?:^|\.)(?:bilibili\.com|biligame\.com|hdslb\.com|bilivideo\.com|"
                                 r"biliapi\.net|w3\.org|schema\.org|example\.com)$", re.I)
# SDK 文档「构建与打包规范」：接口请求 / 脚本 / 样式 / 字体放行的公共前端库 CDN（图片、音视频不放行）
PUBLIC_CDN = set("""cdn.jsdelivr.net fastly.jsdelivr.net gcore.jsdelivr.net unpkg.com cdnjs.cloudflare.com cdn.tailwindcss.com
cdn.bootcdn.net cdn.staticfile.org cdn.staticfile.net lib.baomitu.com npm.elemecdn.com registry.npmmirror.com esm.sh
cdn.skypack.dev ajax.googleapis.com code.jquery.com cdn.bootcss.com at.alicdn.com fonts.googleapis.com""".split())
EXT_MEDIA = re.compile(r"""(?:<(?:img|audio|video|source)\b[^>]*?\ssrc\s*=\s*["']?|new\s+Audio\(\s*["'`]|"""
                       r"""url\(\s*["']?(?=[^)"']*\.(?:png|jpe?g|gif|webp|avif|svg)\b))(?:https?:)?//([^/"'`\s?#)>$]+)""", re.I)
ICE_SERVER = re.compile(r"""["'`](?:stuns?|turns?):([^"'`:?\s]+)""", re.I)
LLM_KEY = re.compile(r"""["'`](sk-[A-Za-z0-9_-]{20,})["'`]""")
EXT_LINK = re.compile(r"""(?:href\s*=\s*["']|window\.open\(\s*["']|location(?:\.href)?\s*=\s*["'])(https?:)?//([^/"'\s?#]+)""", re.I)
IFRAME_SRC = re.compile(r"""<iframe[^>]*\ssrc\s*=\s*["']([^"']+)["']""", re.I)
INPUT_TAG = re.compile(r"<(?:textarea)\b|<input\b(?![^>]*type\s*=\s*[\"']?(?:button|submit|checkbox|radio|range|hidden|file|color|reset|image)\b)", re.I)
FILE_INPUT = re.compile(r"""<input[^>]*type\s*=\s*["']?file""", re.I)
LOCALSTORAGE = re.compile(r"\blocalStorage\.setItem\b|\blocalStorage\[")
INTERVAL_CALL = re.compile(r"setInterval\s*\([^;]{0,400}?\b(" + "|".join(RATE_LIMITED) + r")\b", re.S)
LOOP_CALL = re.compile(r"\b(?:for|while)\s*\([^)]{0,200}\)\s*\{?[^{}]{0,300}?\b(" + "|".join(BATCHABLE) + r")\b", re.S)
PROMISE_ALL_READS = re.compile(r"Promise\.all\s*\(\s*\[.{0,300}?\b(getCloudStorage|getSharedStorage)\b.{0,200}?\b\1\b", re.S)
UNITY_COMPRESSED = re.compile(r"\.(?:data|wasm|framework\.js)\.(?:gz|br)$|\.unityweb$", re.I)


@dataclass
class Report:
    errors: list = field(default_factory=list)
    warns: list = field(default_factory=list)
    infos: list = field(default_factory=list)

    def error(self, msg): self.errors.append(msg)
    def warn(self, msg): self.warns.append(msg)
    def info(self, msg): self.infos.append(msg)


def load(path: str) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    if os.path.isdir(path):
        for root, dirs, names in os.walk(path):
            dirs[:] = [d for d in dirs if d not in SKIP_PARTS]
            for n in names:
                full = os.path.join(root, n)
                rel = os.path.relpath(full, path).replace(os.sep, "/")
                with open(full, "rb") as f:
                    files[rel] = f.read()
    elif path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                if info.is_dir() or any(p in SKIP_PARTS for p in info.filename.split("/")):
                    continue
                files[info.filename] = z.read(info)
    else:
        with open(path, "rb") as f:
            files["index.html"] = f.read()
    return files


def find_entry(files: dict[str, bytes]) -> str | None:
    if "index.html" in files:
        return "index.html"
    tops = [p for p in files if p.count("/") == 1 and p.endswith("/index.html")]
    return tops[0] if len(tops) == 1 else None


def has_call(text: str, method: str) -> bool:
    return re.search(r"\.\s*" + method + r"\s*\(", text) is not None


def check(path: str) -> Report:
    r = Report()
    files = load(path)
    if not files:
        r.error("包是空的")
        return r

    # --- 包结构 ---
    entry = find_entry(files)
    if not entry:
        r.error("找不到入口 index.html：需要在 zip 根目录，或恰好一个一级子目录里")
    else:
        size = len(files[entry])
        if size > ENTRY_LIMIT:
            r.error(f"入口 {entry} 解压后 {size/1024/1024:.2f}MB，超过 1MB 硬上限（create/update/preview 都会报 307000）。"
                    "把内联脚本/样式/base64 图/大 JSON 拆成独立文件；别用单文件打包器产出入口")
        elif size > ENTRY_LIMIT * 0.8:
            r.warn(f"入口 {entry} 已有 {size/1024:.0f}KB，接近 1MB 上限")

    texts: dict[str, str] = {}
    kept = [p for p in files if os.path.splitext(p)[1].lower() in WHITELIST_EXT and os.path.basename(p) not in IGNORED_NAMES]
    if len(kept) > FILES_HARD_LIMIT:
        r.error(f"包内有 {len(kept)} 个有效文件，超过 {FILES_HARD_LIMIT} 个会被平台拒绝提交。"
                "小图合图集 / 雪碧图，零碎 JSON 合并成少量数据文件，短音效做音频精灵，清掉没引用的素材")
    elif len(kept) > FILES_SOFT_LIMIT:
        r.warn(f"包内有 {len(kept)} 个有效文件：官方建议常规项目数百个以内、重度项目也不超过 {FILES_SOFT_LIMIT} 个"
               f"（超过 {FILES_HARD_LIMIT} 拒绝提交），文件多会拖慢审核、上传和首屏")
    maps = [p for p in files if p.lower().endswith(".map")]
    if maps:
        r.warn(f"包里有 {len(maps)} 个 .map（如 {maps[0]}）：官方构建规范要求不要把 SourceMap 打进包，Vite 设 build.sourcemap: false")
    media = [p for p in files if os.path.splitext(p)[1].lower() in MEDIA_EXT]
    if media:
        r.info(f"包里有 {len(media)} 个音频/视频文件：创作者设置里有一项「音视频上传」能力权限（目前只对部分账号测试开放），"
               "未开通时包内音视频会被怎样处理未核实——先用预览确认声音和视频能正常播放")
    for p, b in files.items():
        ext = os.path.splitext(p)[1].lower()
        if ext not in WHITELIST_EXT and os.path.basename(p) not in IGNORED_NAMES:
            r.warn(f"{p}: 后缀 {ext or '（无）'} 不在平台白名单里，发布时会被过滤；页面若依赖它（如 .gltf/.fnt/.ktx2/.mjs、无后缀文件），换成白名单格式（如 .glb/.json/.data/.js）或改名")
        if ext == ".mp4":
            r.warn(f"{p}: 包含 .mp4（Unity 项目带视频常导致黑屏；视频过大也占包体），确认能播放，否则移除；公共 CDN 上的视频会被 CSP 拦截，不能靠换 CDN 解决")
        if UNITY_COMPRESSED.search(p):
            r.warn(f"{p}: Unity 压缩构建产物，官方 FAQ 指出开启压缩是黑屏常见原因，建议构建时关闭压缩")
        if ext in TEXT_EXT:
            texts[p] = b.decode("utf-8", errors="replace")
    if any(os.path.basename(p) in ("package.json", "tsconfig.json") for p in files) or any(p.startswith("src/") for p in files):
        r.warn("包里有 package.json / tsconfig.json / src/，像是传了源码；只传构建产物（dist）")
    total = sum(len(b) for b in files.values())
    if total > 50 * 1024 * 1024:
        r.warn(f"整包 {total/1024/1024:.1f}MB，超过默认 50MB 上限（可在创作者设置申请「大包体上传」，实际上限以发布页「包体大小」显示为准）")

    html = {p: t for p, t in texts.items() if p.lower().endswith((".html", ".htm"))}
    code = "\n".join(texts.values())

    # --- SDK 接入 ---
    used = [m for m in SDK_METHODS if re.search(r"\btoy\s*\.\s*" + m + r"\s*\(", code) or
            re.search(r"\b(?:window\.toy|toy\(\))\s*\.\s*" + m + r"\b", code)]
    uses_sdk = bool(used) or "window.toy" in code
    sdk_tag = any(SDK_SRC in t for t in html.values())
    if uses_sdk and not sdk_tag:
        r.error("代码里调用了 Toy SDK，但没有任何 HTML 引入 " + SDK_SRC +
                "；在入口 <head> 加 <script src=\"//" + SDK_SRC + "\"></script>")
    if sdk_tag:
        # 压缩产物里 toy 常被改名（t.getCloudStorage(...)）：这份名单只用于提示，不参与上面的 ERROR 判断
        seen = [m for m in SDK_METHODS if m in used or (m not in ("share", "navigate") and has_call(code, m))]
        r.info("已引入 Toy SDK" + (f"，检测到调用：{', '.join(seen)}" if seen else "（未检测到具体调用，压缩产物可能匹配不到）"))
    if entry and sdk_tag and SDK_SRC not in texts.get(entry, ""):
        r.warn("SDK 没有在入口 index.html 里引入，确认每个用到 window.toy 的页面都引入了")

    app_only_used = [m for m in APP_ONLY if has_call(code, m)]
    if app_only_used and not re.search(r"isSupport\s*\(", code):
        r.warn(f"用了仅 B站 App 内可用的能力 {app_only_used}，但没看到 isSupport 判断；Web 端会抛 unsupported，需要降级方案")
    if has_call(code, "setContainerMode") and not has_call(code, "onContainerChange"):
        r.warn("调用 setContainerMode 但没有 onContainerChange：Promise 返回不代表切换生效，应先监听再切换并以状态为准")
    if (has_call(code, "requestCamera") or has_call(code, "requestMicrophone")) and not has_call(code, "stopMedia"):
        r.warn("申请了摄像头/麦克风但没看到 stopMedia：用完必须释放设备")
    if not re.search(r"\bsafeArea\b", code):
        r.warn("没看到读取 safeArea：2026-12-14 起新上传或更新的 Toy 使用新版详情页并强制安全区适配，"
               "顶部内容或按钮可能被页面功能按钮挡住——用 getContainerState / onContainerChange 的 safeArea 留白")
    for m in INTERVAL_CALL.finditer(code):
        r.warn(f"setInterval 附近调用了 {m.group(1)}：疑似轮询有频率限制的接口（按 Toy 共享额度 + 按玩家单独上限，易触发 307044）")
        break
    for m in LOOP_CALL.finditer(code):
        r.warn(f"循环体内调用了 {m.group(1)}：应改成一次批量调用")
        break
    m = PROMISE_ALL_READS.search(code)
    if m:
        r.warn(f"Promise.all 里同时发了多个 {m.group(1)}：单个玩家同时发一批请求会被按玩家限流，改成一次调用带多个 key")
    if has_call(code, "getRankInfo") and not has_call(code, "getRankList"):
        r.warn("用了 getRankInfo 但没有 getRankList 降级：宿主页过旧时它会 reject unsupported（isSupport 仍可能为 true），捕获后改用 getRankList")
    if re.search(r"tribeeId\s*:\s*[\"'`]", code):
        r.warn("getTribeeMembership 的 tribeeId 传了字符串：必须是正整数（数字），字符串会本地抛 invalid_param")
    if has_call(code, "getTribeeMembership"):
        r.info("用了 getTribeeMembership：预览态不可用、单个 Toy 每天最多查 20 个不同小站、reject 不等于「不是站友」；结果可被篡改，只做体验分流")
    if has_call(code, "getIdentityToken"):
        r.info("用了 getIdentityToken：只有开通了「外部服务访问」能力权限的 Toy 可用，否则 reject unsupported；令牌要由后端验签，有效期内复用")
    # paid content via charge unlock（2026-12-11 版文档：所有 Toy 可用，档位不设下限）
    if has_call(code, "getChargeUnlock") or has_call(code, "openChargePanel"):
        for m in re.finditer(r"minPrice\s*:\s*(\d+(?:\.\d+)?)", code):
            v = float(m.group(1))
            if v < 100 or v != int(v):
                r.warn(f"minPrice: {m.group(1)}：单位是「分」的正整数（6 元 = 600，12 元 = 1200）；按元传会被当成不到 1 元的档位")
                break
        if has_call(code, "openChargePanel") and not (has_call(code, "onChargeUnlockChange") or "visibilitychange" in code):
            r.warn("调用了 openChargePanel 但没有 onChargeUnlockChange / visibilitychange 重查：收银台拉起不等于付款，回到页面后要重新鉴权")
        if re.search(r"setInterval\s*\([^;]{0,300}?getChargeUnlock", code, re.S):
            r.warn("定时轮询 getChargeUnlock：接口有配额，首次展示前查一次 + 页面重新可见时由 onChargeUnlockChange 处理即可")
        if re.search(r"location\.reload\s*\(", code):
            r.info("代码里有 location.reload()：充电解锁回调里不要整页刷新，会丢掉作品的内存状态")
    if has_call(code, "llmChat"):
        r.info("用了 llmChat：发布后台「AI 接口」要配好 Key 并为这个 Toy 打开开关；预览页不可用；费用走作者的 API 账户，记得设每日次数")
        if "llmCode" not in code:
            r.warn("调用了 llmChat 但没看到按 error.llmCode 处理失败：未开放、未登录、次数用完都会抛错，要提示玩家并有非 AI 的兜底")
        if not re.search(r"""role["']?\s*:\s*["'`]system""", code):
            r.warn("llmChat 没看到 system 提示词：模型输出不经平台审核，必须在 system 里约束输出内容")
        if not re.search(r"isSupport\s*\(", code):
            r.warn("调用 llmChat 前没看到 isSupport 判断：旧环境不要调用")
    if re.search(r"\bscoreNote\s*:", code) and has_call(code, "submitScore") and "withScoreNote" not in code \
            and any(has_call(code, m) for m in ("getRankList", "getRankInfo", "getMyRank")):
        r.warn("提交了 scoreNote 但读榜时没传 withScoreNote: true：拿到的说明会是空串")
    if has_call(code, "getAnnualReport"):
        r.info("用了 getAnnualReport：年报数据 2027-03-31 下线、多数观众没有你的数据、未满 14 周岁实名用户拿不到——确认已有兜底页")
    if uses_sdk and re.search(r"env\(\s*safe-area-inset", code):
        r.warn("用了 CSS env(safe-area-inset-*)：官方建议直接读 SDK 的 safeArea（getContainerState / onContainerChange，已含胶囊），不要自己估")
    if has_call(code, "onPageClose") and not any(has_call(code, m) for m in ("setCloudStorage", "setSharedStorage")) and "visibilitychange" not in code:
        r.warn("只在 onPageClose 里收尾：它不保证送达，重要数据要在产生时或 visibilitychange 时就保存")
    if any(has_call(code, m) for m in RATE_LIMITED) and "307044" not in code:
        r.warn("用了有频率限制的接口（云存储 / 排行榜 / 充电档位 / 内容检测等），但没看到对 307044（限流）的处理：catch 后应指数退避并提示玩家")
    if "toyOpenId" in code and re.search(r"(gtag|_hmt|sensors|umeng|track|analytics)\s*[\.(]", code, re.I):
        r.warn("代码里同时出现 toyOpenId 和埋点调用：toyOpenId 不得写入埋点或公开日志，请人工确认")
    if LOCALSTORAGE.search(code) and not any(has_call(code, m) for m in ("setCloudStorage", "setSharedStorage")):
        r.warn("只用 localStorage 存数据：会被清缓存丢失；重要进度建议用云存档（setCloudStorage）")

    # --- 合规 ---
    ext_scripts = sorted({m.group(1) for t in html.values() for m in re.finditer(r"""<script[^>]+src=["']((?:https?:)?//[^"']+)["']""", t, re.I)
                          if "hdslb.com/bfs/seed/toy/app/sdk/" not in m.group(1)})
    if ext_scripts:
        r.warn(f"从外部地址加载脚本 {ext_scripts[:3]}：使用协议禁止用远程脚本/动态加载规避审核、未经同意接入第三方 SDK——把依赖打包进项目（公共前端库 CDN 只是技术上不拦；其他域名未获批会被 CSP 拦截）")
    for p, t in texts.items():
        if ANALYTICS.search(t):
            r.warn(f"{p}: 疑似统计/埋点代码（{ANALYTICS.search(t).group(0)}）——使用协议 2.5 未经书面同意不得嵌入统计代码")
        if THIRD_PARTY_LOGIN.search(t):
            r.warn(f"{p}: 疑似第三方登录（{THIRD_PARTY_LOGIN.search(t).group(0)}）——Toy 禁止第三方平台登录/跳转")
        if PAYMENT.search(t):
            r.warn(f"{p}: 疑似站外收款/赞助链接（{PAYMENT.search(t).group(0)}）——禁止，引导充电请跳作者 B站主页")
        if ADS.search(t):
            r.warn(f"{p}: 疑似广告 SDK（{ADS.search(t).group(0)}）——Toy 不得放广告/接广告联盟")
        if B23.search(t):
            r.warn(f"{p}: 使用了 b23.tv 短链——约一年后失效，会导致功能失效")
        if BILI_SCHEME.search(t):
            r.warn(f"{p}: 写了 bilibili:// 直链——2026-12-16 起被平台拦截，跳视频 / 空间等改用 toy.navigate")
        if LLM_KEY.search(t):
            r.warn(f"{p}: 疑似把 API Key 写进了前端（{LLM_KEY.search(t).group(1)[:6]}…）——任何人都能拿走；大模型改用 toy.llmChat，Key 放发布后台")
        ice = sorted({m.group(1).lower() for m in ICE_SERVER.finditer(t)})
        if ice:
            r.warn(f"{p}: WebRTC 使用了 STUN/TURN 服务器 {ice[:5]}——域名要登记在「外部服务访问」里，否则审核和运行时都会拦")
        media_hosts = sorted({m.group(1).lower() for m in EXT_MEDIA.finditer(t)
                              if not STORE_ALLOWED_HOSTS.search(m.group(1).split(":")[0])})
        if media_hosts:
            r.warn(f"{p}: 从站外加载图片/音视频 {media_hosts[:5]}——未获批「外部服务访问」的域名会被 CSP 拦截（公共 CDN 也不放行），打包进 ZIP")
        if re.search(r"\bwindow\.open\s*\(", t):
            r.warn(f"{p}: 有 window.open——打开外站会被发布审核拦截，沙箱默认也不放行；站内跳转用 toy.navigate（引擎自带的代码可忽略）")
        req_hosts = sorted({m.group(1).lower() for m in EXT_REQUEST.finditer(t)
                            if m.group(1).lower() not in PUBLIC_CDN and not STORE_ALLOWED_HOSTS.search(m.group(1).split(":")[0])})
        if req_hosts:
            r.warn(f"{p}: 向站外地址发请求 {req_hosts[:5]}——属于「外部服务访问」/「iframe 与外部请求」能力权限的范围，"
                   "先在创作者设置申请并登记域名，未获批会被 CSP 拦截；批一级域名覆盖全部子域名，不支持 *")
        hosts = sorted({m.group(2).lower() for m in EXT_LINK.finditer(t)
                        if not STORE_ALLOWED_HOSTS.search(m.group(2).split(":")[0])})
        if hosts:
            r.warn(f"{p}: 有跳转到站外域名的链接/跳转 {hosts[:5]}——Toy 不得跳站外（2026-12-16 起平台直接拦截），站内跳转用 toy.navigate")

    for p, t in html.items():
        for m in IFRAME_SRC.finditer(t):
            src = m.group(1)
            if re.match(r"^(https?:)?//", src) and "player.bilibili.com" not in src:
                r.warn(f"{p}: iframe 嵌入外部页面 {src[:80]}——Toy 不能通过 iframe 加载外部网页（2026-12-16 起平台直接拦截；B站播放器 player.bilibili.com 除外）")
        if FILE_INPUT.search(t):
            r.warn(f"{p}: 有文件上传 <input type=file>——用户上传图片等属于 UGC 红线，确认仅本地使用、不对他人展示")
    if any(INPUT_TAG.search(t) for t in html.values()) or re.search(r"createElement\(\s*[\"'](?:input|textarea)[\"']", code):
        if not has_call(code, "checkInputSafety"):
            r.warn("页面有文本输入框但没看到 checkInputSafety：若内容会被其他玩家看到（昵称/留言），提交时必须检测；"
                   "昵称不允许用户自建，用 getUserProfile 或系统随机/预置候选")
    if re.search(r"contenteditable|<canvas", code, re.I) and re.search(r"pointermove|touchmove|mousemove", code) \
            and re.search(r"toDataURL|toBlob", code):
        r.info("像是有自由绘制并导出图片的功能：包含用户输入内容（含自由绘制）的 Toy 发布时需开启 --watermark，且绘制内容不要公开给他人")
    return r


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    as_json = "--json" in argv
    if len(args) != 1:
        print(__doc__)
        return 2
    path = args[0]
    if not os.path.exists(path):
        print(f"路径不存在: {path}", file=sys.stderr)
        return 2
    r = check(path)
    if as_json:
        print(json.dumps({"ok": not r.errors, "errors": r.errors, "warnings": r.warns, "info": r.infos},
                         ensure_ascii=False, indent=2))
    else:
        for m in r.errors:
            print(f"ERROR  {m}")
        for m in r.warns:
            print(f"WARN   {m}")
        for m in r.infos:
            print(f"INFO   {m}")
        status = "FAILED" if r.errors else "OK"
        print(f"{status}: {len(r.errors)} error(s), {len(r.warns)} warning(s)")
    return 1 if r.errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
