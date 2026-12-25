---
name: toy-maker
description: "B站 Toy（bilibili.com/toy）全类型作品的创作与开发 skill：测试、工具、生成器/整活、攻略、合集、互动玩法、游戏都覆盖。先实时抓取 Toy 广场（btoy/square）的本周必玩、上升榜、同题材作品做对标，结合爆款规律和各类型手册，把开发者的想法打磨成一份成熟的定稿方案；再负责搭项目、接入 Toy JS SDK（window.toy：云存档、排行榜、共享存档、昵称头像、关注/充电/三连检测、充电解锁付费内容、分享链接与分享图片、二维码、保存图片与视频、年度报告、视频播放器联动、小站站友鉴权、身份令牌、站内与小店跳转、横竖屏与沉浸、安全区、摄像头麦克风、输入内容检测、AI 对话 llmChat）、适配 B站 App、合规自查、构建检查，最后交给官方 toy CLI 发布。只要用户想做/在做/想改一个 B站 Toy，或者只是有个点子想听听能不能火、问做什么类型、要对标、要方案，或提到 Toy 广场、本周必玩、Toy SDK、toy-sdk.js、window.toy、云存档、排行榜、AI 接口、横屏、安全区、审核不过、合规、白屏黑屏、index.html 1MB，就使用本 skill——即使用户没说「skill」「SDK」。纯发布/更新/统计/绑视频的 CLI 操作交给官方 `toy` skill。"
---

# toy-maker：把创意做成能过审、被人玩、被人传的 B站 Toy

Toy 是 B站的互动内容形态：一个跑在 `https://www.bilibili.com/toy/<slug>/` 下的纯前端网页包（测试、小游戏、工具、生成器、互动叙事……），主要在 B站 App 的 WebView 里被打开，也能在电脑浏览器访问。平台提供作者绑定、托管、安全扫描、审核，以及一套 JS SDK（`window.toy`）。

本 skill 管从想法到可发布包的全程：广场对标 → 方案定稿 → 搭项目 → 接 SDK → 适配容器 → 合规 → 构建与自查 → 交给发布。所有类型的 Toy 都适用，不只是游戏。发布本身（`toy create/update`、预览确认、绑视频、看数据）由官方 `toy` skill + `toy` CLI 负责，见文末「交给发布」。

## 资料地图（按需读，不要一次全读）

| 文件 | 什么时候读 |
| --- | --- |
| `scripts/fetch_square.py` | 每次开始构思或给建议前跑一次，拿 Toy 广场当下数据（零依赖、免登录）。 |
| `references/hit-patterns.md` | 解读广场数据的框架：赛道格局、首屏、题材、头部作品的 SDK 用法、各类型的互动信号、长期运营。 |
| `references/playbooks/<类型>.md` | 确定类型后读对应的一份：`test` 测试、`tool` 工具、`game` 游戏、`interactive-play` 互动玩法、`guide` 攻略、`collection` 合集、`meme-generator` 整活/生成器/模拟器。 |
| `references/ops-whitepaper.md` | 官方《Toy 运营白皮书》（https://www.bilibili.com/toy/toy-ops-whitepaper/index.html）：选题命中率、发布传播与导流倍数、四阶平台助推、长线运营与复玩率、官方 6 条运营清单。出方案、谈增长、发布后运营时读。 |
| `references/final-plan.md` | 想法确定、动手前：Toy 版「高度-深度-广度」定稿流程和方案模板。 |
| `references/showcase.md` / `data/showcase.json` | 内置的广场快照（实时抓取失败时用，注意日期）。 |
| `references/sdk-api.md` | 写任何 `toy.xxx()` 调用前。官方 SDK 全文（参数、返回值、限制、环境支持表、频率限制）。**API 细节以它为准，别凭记忆。**（官方原文，随附版本下载于 2026-12-25、官方自注更新 2026-12-23，以文件顶部注释为准，见下方「官方 SDK 文档」） |
| `assets/toy.d.ts` | TS 项目直接拷进 `types/toy.d.ts`，自动获得 `window.toy` 类型。也是数据类接口 `status` 枚举、错误名的权威来源。（官方原文，同上） |
| `references/recipes.md` | 要实现具体功能时：存档系统、排行榜（含参与人数、清除成绩、达成说明）、横屏游戏、新版详情页安全区、结果分享卡与保存视频、关注/充电福利、充电解锁、站友专属、玩家输入、摄像头麦克风、三连检测、站内与小店跳转、自建后端身份校验、AI 对话（llmChat）。 |
| `references/platform-rules.md` | 做技术选型、打包、排查白屏/黑屏/预览不一致时；以及**任何涉及合规的设计决策**（输入框、昵称、外链、登录、付费、广告、音乐素材）。官方 FAQ + 官方更新日志的开发者向浓缩。 |
| `assets/toy-bridge.ts` | 新项目或要接 SDK 时，拷进项目当统一入口：本地开发自动 mock、批量防抖存档、307044 退避、能力检测。 |
| `assets/vite.config.toy.ts` | Vite 项目的 Toy 构建配置模板。 |
| `scripts/toy_maker_check.py` | 构建后、发布前跑一遍（零依赖）。查 SDK 接入、合规风险、白名单外的文件；包结构/路径问题交给官方 `toy_doctor.py`。 |
| `references/publish-guide.md` | 官方发布流程（三种上传方式）、发布表单各选项、发布 FAQ（含文件后缀白名单、文件数上限）、开发最佳实践、能力权限申请、《Toy 使用协议》中开发者会踩到的条款。涉及发布、留档、第三方代码、商标、数据收集、独家运营时读。 |
| `scripts/make_release.py` | 开发完成后：把构建产物整理成「ZIP / 单 HTML / 文件夹」三种上传形态 + 封面图标 + 源码 + 发布信息.md（含 CLI 命令）+ manifest，方便留档和上传。 |

### 官方 SDK 文档（第一次用 SDK 前确认）

`references/sdk-api.md` 和 `assets/toy.d.ts` 是 B站官方文档原文（官网需登录有 Toy 权限的账号才能查看），本 skill 随附 2026-12-25 下载的版本（官方自注更新时间 2026-12-23），版权归哔哩哔哩。要写 `toy.xxx()` 代码时先检查这两个文件在不在、日期是否太旧：

- **在**：直接用，注意文件顶部的日期。
- **不在或明显过期**（例如 `isSupport` 列表出现文档里没有的能力）：请用户打开 https://www.bilibili.com/toy/publish/sdk （登录有 Toy 权限的账号），点「下载 Markdown」和「下载 toy.d.ts」，把文件放到本 skill 目录的 `references/sdk-api.md` 和 `assets/toy.d.ts`（或直接发给你，由你放进去）。当前环境如果有能带用户登录态的浏览器工具，也可以经用户同意后代为下载。
- 用户暂时拿不到时：可以先做设计、方案、广场对标、合规和打包；写 SDK 代码时只用 `references/recipes.md` 和 `assets/toy-bridge.ts` 里出现过的方法与参数，并明确告诉用户「上线前对照官方文档核对一遍」，不要凭记忆补充其他 API。

## 工作流

### 0. 看看广场现在什么在火

用户带着点子来、问「做什么好」、或者要建议时，先跑：

```bash
python3 "<toy-maker-dir>/scripts/fetch_square.py" --search <题材关键词...>
```

输出在当前目录 `.toy-maker/showcase.md`（本周必玩、上升最快、今日推荐、各类型总榜、同题材搜索结果）。读法见 `references/hit-patterns.md`。

- 用的是广场网页自己调用的公开只读接口，不需要登录和浏览器。`--sdk-scan 20` 可以额外统计热门作品用了哪些 SDK 能力（较慢，按需）。
- 装了官方 CLI（v0.8+）的话，`toy plaza --json` 也能看本周必玩、官号视频和分类列表，可作补充或在抓取失败时替代。
- 拿不到（退出码 3 表示用了内置快照，2 表示快照也没有）：说一句，改用快照，或用当前环境里任何能开网页的工具看 https://www.bilibili.com/btoy/square ，都不行就跳过，不影响后面的步骤。
- **热度 ≠ 值得模仿**：福利领取、信息差、拉人互助类高游玩作品贴着红线、几乎零互动，不作为对标。
- 引用具体作品和数字时带链接和抓取日期。

### 1. 定类型、出方案

先帮开发者定类型——不是所有点子都该做成游戏：

| 用户想要的体验 | 建议类型 | 手册 |
| --- | --- | --- |
| 回答问题得到一个「我是谁」的结果 | 测试 `TEST` | `playbooks/test.md` |
| 帮某群人查、算、规划、匹配 | 工具 `TOOL` | `playbooks/tool.md` |
| 有输赢、有关卡、有分数 | 游戏 `GAME`（未成年人不能玩） | `playbooks/game.md` |
| 没有输赢的玩具：音乐、捏人、创作、互动展览、教学实验 | 互动玩法 `INTERACTIVE_PLAY` | `playbooks/interactive-play.md` |
| 图鉴、卡组库、收集对照、逛展指南 | 攻略 `GUIDE` | `playbooks/guide.md` |
| 作者作品集、主题精选 | 合集 `COLLECTION` | `playbooks/collection.md` |
| 一个梗、一键生成、XX 模拟器、转盘 | 多为其他 `OTHER` | `playbooks/meme-generator.md` |

然后读对应手册，并**在开发者想法确定后走 `references/final-plan.md`**：拿广场对标、找目标背后的目标、按类型手册补齐首屏/循环/回访/传播/视频/SDK/合规，用几个专业视角挑错，输出一份定稿方案，开发者确认后再写代码。小改动、修 bug、纯技术问题不需要走这一步。

动手前要对齐的硬约束（已经清楚的就别问）：

- **分类**：选「游戏」后未成年人自动无法游玩——面向全年龄的轻互动考虑「互动玩法」或「测试」。
- **主要设备**：B站 App 手机竖屏是主场；横屏要接容器能力（见 §4）。PC 浏览器也能玩，但没有容器/分享/存相册能力。
- **要不要账号数据**：云存档、排行榜、昵称头像、关注/充电/三连检测，每一项都会带来授权弹窗或登录要求，按需接。
- **免交互可见内容**：不做任何互动也能玩到实质内容；关注/充电/三连只能解锁额外奖励。
- **分享点**：结算页/结果卡是天然分享点（`toy.share` / `toy.sharePicture` / `toy.getQrCode` / `saveImageToAlbum`；GIF、视频用 `saveMediaToAlbum`）。

### 2. 技术选型与脚手架

- 推荐：原生 HTML/Canvas 2D、Vite + 任意框架、Phaser、Three.js、PixiJS；引擎类 Unity WebGL 可用（注意关压缩、别带 .mp4）；Godot 4 Web 兼容性一般、包大，Web 向优先前两类。
- WebGPU 取决于 WebView 和设备，**必须有 WebGL/WebGL2 兜底**。
- 只传**构建产物**，入口 `index.html` 在 zip 根目录（或唯一一级子目录）。
- 资源一律**相对路径**；构建工具设 `base: './'`（Vite）/ `publicPath: './'`（webpack/Vue CLI）/ `"homepage": "."`（CRA）。
- 路由用 **hash 模式**（`#/page`）或多 HTML 文件；history 模式刷新会 404。
- **入口 index.html 解压后 ≤ 1MB 是硬上限**（超了 create/update/preview 都报 `307000`）。别用 `vite-plugin-singlefile` 这类单文件打包产出入口；大数据、base64 图都拆成独立文件。
- 整包默认上限 50MB（可在创作者设置申请「大包体上传」，以发布页「包体大小」显示为准）；只有白名单后缀会被发布，可执行文件/后端脚本/无后缀文件会被过滤。白名单 2026-12 已扩充（`.txt .xml .glb .bin .otf .avif .mov` 等），完整清单见 `references/publish-guide.md`；`.gltf .fnt .ktx2` 仍不在名单。
- **文件数**：常规项目控制在数百个以内，重度项目 ≤2,000，**整包超过 10,000 个文件会被拒绝提交**。小图合图集/雪碧图，条目数据合并成少量 JSON，短音效做音频精灵；`.map` 不要打进包。
- 包里带本地音频/视频文件对应「音视频上传」能力权限（创作者设置，目前只对部分账号测试开放）；未开通时包内 `.mp3` / `.mp4` 会被怎样处理**未核实**，带音频的项目先用预览确认。
- Vite 项目直接用 `assets/vite.config.toy.ts` 模板（相对 base、不出 sourcemap、小资源内联、contenthash、vendor 拆包，利于平台跨版本复用缓存）。

### 3. 接入 SDK

在 `index.html` 的 `<head>` 里引入（协议相对地址，原样照抄）：

```html
<script src="//s1.hdslb.com/bfs/seed/toy/app/sdk/toy-sdk.js"></script>
```

要点（细节以 `references/sdk-api.md` 为准）：

- 除 `onContainerChange` / `onPlayerChange` / `onPageClose` / `onChargeUnlockChange`（同步返回取消函数）外全部返回 Promise。错误 message 带 `[ToySDK]` 前缀。
- **两类失败形态不同**：用户/作者/视频互动、充电档位这些数据类接口**不抛错，用 `status` 字段表达**（`ok / partial / unauthorized / denied / unsupported / ...`），先判 `status === 'ok'` 再读 `data`；云存储、共享存档、排行榜（含 `getRankInfo` / `clearScore`）、`getAuthorVideoRange`、`getAnnualReport`、`saveMediaToAlbum`、`getIdentityToken` 失败时 **reject**，要 `try/catch`。`getTribeeMembership` 有自己的 4 个 `status`（`member / not_member / anonymous / station_unavailable`），查不成时 reject——reject 不等于「不是站友」。
- 仅 App 内可用：`saveImageToAlbum`、`saveMediaToAlbum`、`share`、`sharePicture`、`closeBrowser`、`onContainerChange`、`getContainerState`、`setContainerMode`、`onPlayerChange`、`getPlayerState`、`setPlayerState`、`onPageClose`。调用前 `await toy.isSupport('xxx')`，Web 端给替代方案（如 `<a download>`、展示二维码）。
- **必须在用户手势里直接调用**：`navigate`、`requestCamera`、`requestMicrophone`、`openChargePanel`；`getUserProfile` / `getIdentityToken` 首次授权也要由用户操作触发。别在 `await` 了别的网络请求之后再调，手势激活可能已失效。
- 本地开发没有 `window.toy`（或 SDK 只认 `/toy/<slug>/` 路径），所以**通过一层桥接调用**，别在业务代码里到处直接写 `window.toy`。`assets/toy-bridge.ts` 已经处理：SDK 不可用时自动用 localStorage mock、批量防抖写存档、页面隐藏时落盘、307044 指数退避。拷进项目后按需裁剪。
- TS 项目把 `assets/toy.d.ts` 拷进 `types/toy.d.ts`。

2026-11 版 SDK 新增的能力（写法见 `references/recipes.md` §14–§18）：
- **充电解锁付费内容**：`getChargeUnlock({ minPrice })` + `openChargePanel` + `onChargeUnlockChange`。**所有 Toy 直接可用，不用开白名单**（2026-12 版文档改的，旧说法「需白名单、仅 ≥12 元档」已作废）；`minPrice` 单位是**分**，门槛自己定、不设下限（6 元传 `600`，12 元传 `1200`），可以分多档；预览态返回 `unsupported`，要正式发布后测；只有 `status === 'ok' && data.unlocked` 才放行，其余状态一律按未解锁；拉起收银台不等于付款成功；不要轮询；回调里只换 UI、不要整页刷新。
- **分享图片本身**：`sharePicture({ url | base64Data })`，和 `share`（分享链接）不同，适合成绩海报、表情包；base64 上限 2M。
- **作者视频按时间取**：`getAuthorVideoRange({ start, end })`，unix 秒，跨度 ≤366 天，每批 50 条，`hasMore` 续取时 `end` 固定、按 `bvid` 去重。
- **年度报告**：`getAnnualReport({ edition: '2026' })`，读当前观众和「年度挚爱 UP」之间的年度数据，做「粉丝 × UP 年度回忆」类 Toy。首次调用平台弹授权协议，拒绝会直接关闭 Toy；12 月下旬前返回示例数据；**2027-03-31 下线**，必须准备兜底页；未满 14 周岁的实名用户拿不到数据。错误类型里 `no_annual_data`（这个观众没有数据）、`annual_report_offline`（该期已下线）和 `http_error`（服务暂不可用）要分开给文案（前两个只写在 `toy.d.ts` 里）。
- **联动视频播放器**：`onPlayerChange` / `getPlayerState` / `setPlayerState`，读写宿主视频的进度、播放、静音（毫秒）；回调不按帧推送，进度要按 `position + (Date.now() - timestamp) * rate` 自己插值。
- **页面关闭通知**：`onPageClose` 不保证送达，只能做尽力而为的收尾，存档要在产生时就写。
- `navigate` 新增 `type: 'topic'`（话题，`id` 为 topic_id）。

2026-12 版 SDK 新增的能力（文档自注 2026-12-11；写法见 `references/recipes.md` §3、§6、§9、§13、§19、§20）：
- **保存 GIF / 视频到相册**：`saveMediaToAlbum({ type, url | base64Data | blob })`，仅 App。`url` ≤200MB；base64 / blob 图片 5MB、视频 20MB，视频优先传 `url`。`isSupport('saveMediaToAlbum')` 为 false 的老客户端：图片自动降级，视频直接 reject。失败原因看 `error.saveReason`。
- **榜单参与人数**：`getRankInfo()` 返回 `{ total, list }`，`total` 是当期榜去重参与人数（不受前 100 名限制，游客可读）。宿主页过旧时会 reject `unsupported`，而 `isSupport` 仍可能是 true——捕获后降级到 `getRankList`。
- **清除本人成绩**：`clearScore({ boards })`，总/月/周/日榜一并清，只能清当前玩家自己的，清后可重新提交。作者侧另有发布平台「排行榜管理」页可手动补录成绩。
- **小站站友鉴权**：`getTribeeMembership({ tribeeId })`，`tribeeId` 必须是**数字**（传字符串抛 `invalid_param`）。不弹确认框；单个 Toy 每天最多查 20 个不同小站；预览态 `unsupported`。返回值可被篡改，只做体验分流，不要凭它发放权益。
- **身份令牌**：`getIdentityToken()` 返回 10 分钟有效的 JWT，交给自建后端验签（公钥 JWKS 或回源接口）。**只有开通了「外部服务访问」能力权限的 Toy 能用**，否则 reject `unsupported`（此时 `isSupport` 仍为 true）。`toyOpenId` 是公开标识，不能单独证明身份。
- **主站等级**：`getUserProfile()` 多返回 `level`（0–6）。`undefined` 表示拿不到，按「无法判断」处理，不要当 LV0；确认弹窗文案随之加了「账号等级」。
- **`navigate` 扩到 19 种**：新增站内 9 类（`live / pgc / article / dynamic / favorite / audio / cheese / game / manga`）和商业 3 类（`shop` 小店、`creative` 创意、`item` 商品）。新 9 类先 `isSupport('navigate.<type>')` 探测；`id` 有严格格式（纯数字，或 `ss` / `ep` 加数字）；商业跳转不能带 `extra`；`item` 要求作者开通悬赏带货且 App ≥9.22.0；预览态 `shop` / `item` 抛 `jsb_error`，要在正式 Toy 里验证。

2026-12-23 版文档新增（写法见 `references/recipes.md` §3、§13、§22）：
- **AI 对话**：`llmChat({ messages, maxTokens?, temperature? })`，非流式，App 和 Web 都可用。用的是作者在发布后台「AI 接口」托管的 Key，**前端拿不到也不需要 Key**，要做 AI 功能时优先用它，不必自建后端。前提：作者配好 Key 并为这个 Toy 打开开关（否则 `no_credential`）、玩家已登录；**预览页不可用**。上限：1–50 条消息、合计 ≤20000 字符、`maxTokens` ≤2048。输入会过平台审核（不过抛 `content_rejected`），**输出不审核**，必须在 `system` 里约束。失败看 `error.llmCode`，`error.message` 可直接给玩家看。费用走作者自己的 API 账户，发布前提醒作者设好「每位玩家每分钟」「每 Toy 每天」次数。
- **排行榜达成说明**：`submitScore({ ..., scoreNote })` 附带「用什么打出来的」（≤200 个 Unicode 码点，超长整次提交失败）；读的时候要传 `withScoreNote: true`，否则是空串。说明所有人可见，含玩家输入时先过 `checkInputSafety`。
- **榜单有约 3–5 秒缓存**：结算后直接显示本地成绩和 `submitScore` 的返回值，不要立刻反复拉榜单。
- **`navigate` 扩到 21 种**：新增 `collection`（收藏集，`id` 为 act_id，可带 `extra.lottery_id`）和 `suit`（装扮），不依赖 App 版本。
- **外部资源规则写明了（CSP）**：图片、音视频只放行包内文件、`data:`/`blob:`、B站域名和已获批「外部服务访问」的域名，**公共 CDN 上的图片和音视频会被拦**；脚本、样式、字体、`fetch` 另外放行 19 个公共前端库 CDN。获批一级域名自动覆盖子域名，不支持 `*`；WebRTC 的 `stun:`/`turn:` 域名也要登记。见 `references/platform-rules.md` §2。
- **云存档可被玩家撤回授权**（只写在 `toy.d.ts`）：在 App「更多 → 授权管理」撤回后，读写会重新弹窗，拒绝则抛 `user_denied`，要能退回本地存档。

**频率限制**（超限报 `307044`）分两层：同一 Toy 所有玩家共享一份额度，同一个玩家也有单独上限——所以进页面用 `Promise.all` 同时发一批请求、定时轮询，即使总量不大也会被拦。范围：云存储、共享存档、排行榜、充电档位、`checkInputSafety`（超限是**抛错**，不是返回 `unavailable`）、`getIdentityToken`、`getTribeeMembership`。做法：云存储当存档不当内存、批量代替循环、读结果缓存不轮询、排行榜结算时提交一次、充电/站友/令牌结果在页面内复用、内容检测只在提交时调一次、失败指数退避。**具体阈值不公开且可调，不要写死数字做节流，也别向用户报具体 QPS。** 拉取要设计「加载中」状态，别假设瞬时完成。

各能力的完整写法见 `references/recipes.md`。

### 4. 适配 B站 App 容器

- `<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">`。
- 横屏 / 沉浸：先 `onContainerChange` 监听，再 `setContainerMode({ orientation: 'landscape', immersive: true })`；`Promise<void>` 不代表生效，**以收到匹配的状态为准**。手机不支持「横屏且非沉浸」。需要 B站 App 9.9.0+；旧客户端要做旋转自适应兜底（CSS 检测宽高比，提示用户旋转）。
- **新版详情页（2026-12-14 起新上传或更新的 Toy 都用它，App 9.17.0+）强制安全区适配**：Toy 全屏展示，顶部状态栏、胶囊和底部互动条会压住页面边缘，没适配的作品顶部内容或按钮会被挡住。已上线且没更新的 Toy 保持旧样式，但只要再更新一次就会切过去。所有 Toy（不只横屏游戏）都要读 `safeArea` 留白，写法见 `references/recipes.md` §10。
- 安全区：**直接用 SDK 返回的 `safeArea`（CSS px，已包含右上角胶囊）**，不要用 `window.innerHeight` 或 CSS `env(safe-area-inset-*)` 自己估；非沉浸态通常为 0；方向、尺寸会变，用 `onContainerChange` 跟进。**交互元素不要放在安全区里（尤其顶部）**；沉浸模式下评论栏会隐藏。
- 视口变化后要重新布局：Canvas 重设尺寸；Phaser 在 `onContainerChange` 里 `game.scale.refresh()`，再加一次延时重试兜底（全屏横屏后画面变小的已知问题）。
- 多机型按键：允许玩家在设置里调整虚拟按键位置；设置类入口收进二级菜单。
- 半屏：发布页勾了「支持边看边玩」后，从视频播放页、视频提及、评论区打开时 Toy 以半屏展示（上半屏视频、下半屏 Toy）。勾之前先用 `onContainerChange` 的 `viewport` 做好矮视口布局；这个选项只在网页发布表单里有，CLI 没有对应参数。
- 传感器：设备方向和运动传感器已放行（官方 12.16 更新日志），摇一摇、重力感应可以做；iOS 上的权限弹窗行为未核实，要真机测。用户位置、超广角镜头仍不支持。
- 音频：移动端需用户手势后才能出声，首屏放「点击开始」解锁 AudioContext。
- 本地存储会被清缓存，重要进度走云存档；云存档需要登录，未登录时要能降级为本地。
- 鸿蒙版能进但无点赞评论；国际版功能较少；Safari 上传发布有问题（这是发布端，不影响玩家）。

### 5. 合规：设计时就避开，别等审核打回

最常见的打回/下架原因（完整清单与灰区判断见 `references/platform-rules.md` 的合规部分）：

- **UGC 是安全红线**：用户自由输入文字、上传图片/拍照后公开、聊天室、画板等，平台正在收敛为权限点审核。必须有输入时：只用于自己可见，或在提交时调 `toy.checkInputSafety`（`unavailable` 不等于通过），并且不允许用户上传底图。接入 `checkInputSafety` 后可自动豁免「用户内容输入」权限审核（官方 12.16 更新日志）。用 iframe 做聊天室同样不行。含用户输入内容（包括自由绘制）的 Toy 发布时开 `--watermark`。
- **昵称头像**不能让用户自建，只能用 `getUserProfile` 拿到的或系统随机/预置候选。
- **不能跳站外**：不放外链、不接第三方登录（QQ、TapTap、微信……）、不放爱发电/收款码、不接广告联盟 SDK、不做支付。**2026-12-16 起平台直接拦截**（已发布的 Toy 也算）：跳到站外网页的链接、iframe 加载外部网页、直接写的 `bilibili://` 链接。跳转一律用 `toy.navigate`（视频/空间/搜索/动态/小站/其他 Toy/直播间/专栏/小店/收藏集等 21 种，见 recipes §13）；`<a target="_blank">` 外链、`window.open`、提交到外站的表单会被发布审核拦截。不用 b23 短链（约一年失效）。播 B站视频用 player.bilibili.com 播放器 iframe。
- **不锁基础功能**：至少一份内容免交互可得；关注引导放在复活/强化/新武器等环节，别放主线必经处；不做常驻式引导。
- **版权**：素材、BGM、音效都要可商用或已授权；同人/二创自行判断版权方态度；模拟真实机构/App 界面要显著标明「非真实」。
- **toyOpenId** 不是鉴权凭证，不要写入埋点或公开日志。
- AI 功能优先用 `toy.llmChat`（Key 托管在发布后台，不用申请外部域名）；API Key 任何时候都不能写进前端。
- 自建后端/调用自有 API、直连外部 AI 要先在「创作者设置 → 能力权限」开通「外部服务访问」（按账号申请，每个工作日 14 点集中处理）；嵌 iframe 或向站外地址发请求对应「iframe 与外部请求」（粉丝数或作品使用量达门槛才能开）。开通后用 `getIdentityToken` 在后端校验玩家身份。问卷可以做但要自建后端且不收敏感信息。
- **使用协议里容易忽略的几条**（详见 `references/publish-guide.md` 第四节）：不嵌统计/埋点代码和未经同意的第三方 SDK；依赖库打包进项目，不用远程脚本、动态加载、热更新绕过审核；名称/封面/图标不带「哔哩哔哩」「bilibili」「小电视」等平台标识，也不暗示官方合作；收集数据要先征得同意且只收必需的；协议写明服务期内平台有独家运营权，打算多平台同发的要提醒开发者看原文、先问平台。

### 6. 测试

- 本地：`npm run dev`，桥接层自动 mock；可加 `?toymock=0` 强制关闭 mock 验证降级路径。
- 真机：没有独立测试环境。用「链接访问」或「密码访问」发布，再用小号在 B站 App 里打开测试；或者另建一个测试用 Toy 与正式 Toy 分开。预览页与真实环境可能略有差异，以 App 内实测为准。
- 重点测：横竖屏切换与旧版本客户端、刘海屏安全区、未登录/拒绝授权路径、弱网下存档与榜单加载态、PC 浏览器（容器能力不可用的降级）。

### 7. 构建后自查

```bash
python3 "<toy-maker-dir>/scripts/toy_maker_check.py" <dist目录|zip|html> [--json]
```

它查：入口与 1MB 上限、文件数（>2,000 提醒、>10,000 报错）、SDK 有没有引入、App 专属能力有没有 `isSupport` 守卫、有没有读 `safeArea`（新版详情页强制适配）、`setContainerMode` 是否配了监听、摄像头麦克风是否 `stopMedia`、存档/榜单轮询与 `Promise.all` 并发读、`minPrice` 是否按元传、`tribeeId` 是否传了字符串、`llmChat` 的错误处理与 `system` 约束、写死在前端的 API Key、`scoreNote` 读写是否成对、输入框与 `checkInputSafety`、外链/`bilibili://` 直链/第三方登录/收款/广告/b23、外部 iframe 与站外请求、会被 CSP 拦的外链图片音视频、`window.open`、STUN/TURN 域名、只用 localStorage 存进度、可能被过滤的文件后缀、包里的 `.map`、Unity 压缩与 .mp4 等。ERROR 先修；WARN 逐条讲给用户听，由用户判断（静态匹配在压缩产物里会有误判）。

如果装了官方 `toy` skill，再跑它的 `scripts/toy_doctor.py`（资源绝对路径、hash 路由、封面比例、contenthash、HTML 体积形态等），两者互补。

### 8. 打包留档，交给发布

开发完成、自查通过后，**主动**生成发布留档包，不用等用户要：

```bash
python3 "<toy-maker-dir>/scripts/make_release.py" <dist目录> --title "<Toy 名称>" --slug <页面地址> \
  --category <分类> --poster <封面> --icon <图标> --summary "<一句话简介>" [--description 介绍.md] \
  [--watermark] [--activity <活动code>] [--toy-id <已发布的id，更新时用>] --source <项目根目录>
```

产出 `release/<slug>-<时间>/`：
- `1-zip/<slug>.zip`、`2-html/index.html`、`3-folder/<slug>/`——对应官方发布页的三种上传方式（拖 ZIP / 拖单个 HTML / 选文件夹）。单 HTML 只在能安全内联成 ≤1MB 单文件时生成，否则写明原因（多文件项目通常不适用，这是正常的）。
- 只保留白名单后缀的文件，被排除的会列出来；`.DS_Store`、`node_modules`、`toy.yaml` 等自动去掉。
- `cover.*` / `icon.*`（校验格式、4:3、图标 ≤512KB ≤1024px）、`source-<slug>.zip`（源码，不含 node_modules/dist/.git）。
- `发布信息.md`：表单该填什么、三种网页上传步骤、在本目录下可直接运行的 CLI 命令（先预览、确认后加 `--yes`）、自查结果、留档说明；`manifest.json`：每个文件 sha256。

脚本有 ERROR（slug 不合法、入口超 1MB、封面图标格式不对、自查未通过）时先修再发。把留档目录和 `发布信息.md` 的要点告诉用户；协议 2.8 要求开发者自行备份，提醒用户把整个目录存好（不必提交到公开仓库）。

发布本身走官方 `toy` CLI 和官方 `toy` skill，不要自己拼流程：

- 没装 skill：`npx -y skills add bilibili/toy --skill toy -g -y`；没装 CLI：`curl -fsSL https://boss.hdslb.com/toy-cli/toy/install.sh | bash`，再 `toy login`。**安装和 `toy upgrade` 都会下载并替换本机文件，执行前先征得用户同意**；觉得缺功能时先 `toy upgrade --check` 看有没有新版（2026-12-25 最新 v0.9.1）。
- 装了就按官方 skill 走（`--help-json` 发现参数、`--json` 输出、**先预览 → 用户明确确认 → 才加 `--yes` 提交审核**、slug 发布后不可改）。
- 首发建议「链接访问」测试，确认后再改「所有人可见」（公开才进 Toy 广场）。审核通常 10 分钟内；新建 Toy 的封面图标也要审核，期间可能不显示。机审误伤可以在发布平台直接发起申诉（先 AI 二次复核，不过再转人工）。
- CLI v0.8 起 `create` / `update` 支持 `--app-only`：端外浏览器只显示「请在 App 内打开」引导页，适合付费内容等不想被端外访问的 Toy（它按 UA 判断，只是降低绕过风险，不是鉴权）。另有 `toy plaza`（看广场）、`toy notify`（创作者通知，只读）、`toy token`（CI/CD 部署令牌）、`toy shared-storage`（共享存档的创建/授权/撤销/删除）、`toy stats`（PV/UV、次日留存，区间最长 90 天）、`--theme dark|light`（展示主题）；v0.9.0 新增 `toy review-info [toy-id]`（输出提审信息，找人工审核沟通时直接粘贴；子参数未核实，用 `--help` 看）。
- `--activity` 的 code 以 `toy create --help` 和发布页「参与活动」当前选项为准，不要沿用旧活动的 code。发布表单的「支持边看边玩」（半屏）CLI 没有对应参数，要在网页上勾。
- 封面建议 4:3（如 1200×900），图标 PNG/JPEG ≤512KB、≤1024px，二者是不同字段。
- 发布后：绑定本人视频（一个视频只能绑一个 Toy），推荐一条横屏 + 多条竖屏切片；多次修改攒一起更新以减少审核次数。

### 9. 发布后运营

发布不是终点。按 `references/ops-whitepaper.md` 帮开发者把运营排上日程：
- 自测完**转公开发布**，自动生成的动态别删；
- 1 条 1 分钟以上横屏演示（导流 8.6 倍）+ 数条 15–30 秒竖屏切片（5.5 倍）+ 1 篇带图小站帖，视频绑定 Toy，简介和置顶评论贴带 `/index.html` 的完整链接；
- 按四阶助推（1 万 / 5 万 / 10 万）对照数据，到了门槛做对应动作（如 1 万后带视频找运营争取联合投稿）；
- 每次迭代重发一条视频；最后用官方 6 条运营清单逐项过一遍。

## 遇到问题时的排查顺序

1. **白屏 / 资源 404**：绝对路径、history 路由、zip 根目录没有 index.html、分享链接缺 `index.html`、slug 与历史条目重复。
2. **Unity 黑屏**：关闭构建压缩、移除 .mp4（公共 CDN 上的视频会被 CSP 拦，只能放 B站视频播放器 iframe，或放到已获批「外部服务访问」的自有域名）。资源 404 先看后缀在不在白名单：`.glb .bin .cconb .txt .xml` 等 2026-12 已加入，`.gltf .fnt .ktx2`、`.mjs`、无后缀文件仍会被过滤（网页上传选包时会弹窗列出被过滤的文件）。
3. **SDK 调用报错**：看 `[ToySDK]` 前缀的 message；`unsupported` → 环境不支持（Web 端/外部浏览器/不在 `/toy/<slug>/` 下）；`invalid_param` → 对照 `references/sdk-api.md` 的参数约束；`307044` → 频率限制，退避；`jsb_error` → 预览态里调了 `navigate` 的 `shop` / `item`，进正式 Toy 验证；数据类接口看 `status`。
4. **横屏不生效**：客户端版本 < 9.9.0、没先监听、手机上横屏没同时开沉浸。
5. **顶部内容或按钮被挡住**：新版详情页没做安全区适配，读 `safeArea` 留白（§4）。
6. **链接点了没反应**：站外链接、`bilibili://` 直链、外部 iframe 自 2026-12-16 起被平台拦截，改用 `toy.navigate`。
7. **外链图片 / 音视频不显示**：多半被 CSP 拦了（控制台有 Content Security Policy 报错），打包进 ZIP 或申请域名。
8. **AI 不回话**：看 `error.llmCode`——`no_credential` 去发布后台「AI 接口」给这个 Toy 开开关；`invalid_key` / `insufficient_quota` / `model_unavailable` 是作者 API 账户的问题；预览页本来就不可用。
9. **审核不通过**：按原因改；认为是误伤就在发布平台申诉，需要找人工时用 `toy review-info`（CLI v0.9.0）导出提审信息。
10. **预览正常发布后异常**：带复现信息到 Toy 开发者小站反馈。

## 刷新官方文档

SDK 在持续迭代（`references/sdk-api.md` 顶部写着抓取日期）。用户提到新能力、或者 `isSupport` 列表里出现文档里没有的名字时，重新拉一次：打开 `https://www.bilibili.com/toy/publish/sdk`（需登录有 Toy 权限的账号；没登录会被重定向到 /toy/intro），点「下载 Markdown」和「下载 toy.d.ts」，覆盖 `references/sdk-api.md`（保留顶部来源注释）与 `assets/toy.d.ts`。官方 FAQ：`https://www.bilibili.com/opus/1241171666570051585`；官方更新日志：Toy 开发者小站「官方日志」分类 `https://www.bilibili.com/tribee/home/86?category_id=799`（规则变化常常先写在这里，FAQ 会滞后），有更新时同步到 `references/platform-rules.md`。发布流程、开发最佳实践、能力权限的变化同步到 `references/publish-guide.md`。打开这些页面用当前环境里任何能带登录态的浏览器工具；没有就请用户自己下载后提供文件。

内置广场快照的刷新（维护者用）：`python3 scripts/fetch_square.py --out data --sdk-scan 40 && mv data/showcase.md references/showcase.md`。广场规律有明显变化时同步更新 `references/hit-patterns.md`。
