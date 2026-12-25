/**
 * toy-bridge.ts —— B站 Toy JS SDK 的项目内统一入口（toy-maker skill 模板）
 *
 * 拷进项目（如 src/toy-bridge.ts），配合 types/toy.d.ts 使用。业务代码只 import 这里，
 * 不直接碰 window.toy，好处：
 *   - 本地开发 / 非 B站环境自动切到 localStorage mock，页面照样能跑；
 *   - 存档统一走「内存 → 关键节点批量落盘」，天然符合频率限制最佳实践；
 *   - 307044 限流统一指数退避；
 *   - 横竖屏切换返回「是否真的生效」；安全区写成 CSS 变量（新版详情页强制适配）；
 *   - 充电档位、站友、身份令牌、榜单在页面内复用，不重复请求（限流分「按 Toy」「按玩家」两层）。
 *
 * 前置：index.html <head> 中引入
 *   <script src="//s1.hdslb.com/bfs/seed/toy/app/sdk/toy-sdk.js"></script>
 *
 * URL 开关：?toymock=1 强制 mock；?toymock=0 禁止 mock（用来验证 SDK 缺失时的降级路径）。
 * mock 专用：?toycharge=600 模拟已充电到 6 元档（单位分）；?toytribee=member 模拟小站站友。
 * ?toyllm=<llmCode> 模拟 llmChat 失败，如 up_quota_exceeded。
 * 对应 SDK 文档 2026-12-23 版（toy.d.ts 下载于 2026-12-25）。
 * 按需删减，不用的能力别留着。
 */

export type ToyEnv = 'sdk' | 'mock'

type Ability = Parameters<ToySDK.Toy['isSupport']>[0]

const LS_PREFIX = 'toy-mock:'

// ---------------------------------------------------------------------------
// 初始化
// ---------------------------------------------------------------------------

let toyRef: ToySDK.Toy | null = null
let env: ToyEnv = 'mock'

function mockFlag(): boolean | null {
  const v = new URLSearchParams(location.search).get('toymock')
  return v === '1' ? true : v === '0' ? false : null
}

/** 等 SDK 挂上 window.toy；拿不到时按开关决定是否用 mock。应用启动时 await 一次。 */
export async function initToy(timeoutMs = 3000): Promise<ToyEnv> {
  if (toyRef) return env
  const forced = mockFlag()
  if (forced !== true) {
    const start = Date.now()
    while (!window.toy && Date.now() - start < timeoutMs) {
      await new Promise((r) => setTimeout(r, 50))
    }
  }
  if (window.toy && forced !== true) {
    toyRef = window.toy
    env = 'sdk'
  } else if (forced === false) {
    throw new Error('[toy-bridge] SDK 未加载且 ?toymock=0 禁止 mock')
  } else {
    toyRef = createMockToy()
    env = 'mock'
    console.info('[toy-bridge] 使用本地 mock（非 B站环境或强制 mock）')
  }
  return env
}

export function toy(): ToySDK.Toy {
  if (!toyRef) throw new Error('[toy-bridge] 先 await initToy()')
  return toyRef
}

export function toyEnv(): ToyEnv {
  return env
}

const supportCache = new Map<Ability, Promise<boolean>>()

/**
 * 能力检测（带缓存）。App 专属能力（share / sharePicture / saveImageToAlbum / saveMediaToAlbum / 容器与播放器控制 /
 * closeBrowser / onPageClose）调用前必查。也可探测 'navigate.<type>'（见 canNavigate）和 'getUserProfile.level'。
 * 注意 isSupport 只说明 SDK / 客户端有这个能力：getIdentityToken（要开通「外部服务访问」）、getRankInfo（宿主页过旧）
 * 即使返回 true 也可能在调用时 reject unsupported，调用处仍要 catch。
 */
export function supports(ability: Ability): Promise<boolean> {
  if (!supportCache.has(ability)) {
    supportCache.set(ability, toy().isSupport(ability).catch(() => false))
  }
  return supportCache.get(ability)!
}

// ---------------------------------------------------------------------------
// 错误与退避
// ---------------------------------------------------------------------------

export function isRateLimited(err: unknown): boolean {
  const e = err as { type?: string; code?: number } | null
  return !!e && e.type === 'http_error' && e.code === 307044
}

/** 只对 307044 做指数退避重试；其他错误立即抛出。不要用它包轮询。 */
export async function withBackoff<T>(fn: () => Promise<T>, retries = 3, baseMs = 1000): Promise<T> {
  for (let attempt = 0; ; attempt++) {
    try {
      return await fn()
    } catch (err) {
      if (!isRateLimited(err) || attempt >= retries) throw err
      const delay = baseMs * 2 ** attempt + Math.random() * baseMs
      await new Promise((r) => setTimeout(r, delay))
    }
  }
}

// ---------------------------------------------------------------------------
// 存档：内存为主，关键节点批量落盘
// ---------------------------------------------------------------------------

export interface SaveStore<T extends Record<string, unknown>> {
  /** 当前存档（内存）。游玩中直接读写这里。 */
  readonly data: T
  /** 改内存 + 标脏，不发请求。 */
  set<K extends keyof T>(key: K, value: T[K]): void
  /** 把脏键一次性写云端。在结算、过关、退出前调用；页面隐藏时也会自动调用。 */
  flush(): Promise<void>
  /** 最近一次 flush 是否失败（未登录、限流重试耗尽等），UI 可据此提示「存档未同步」。 */
  readonly lastError: unknown
}

/**
 * 创建存档。每个顶层 key 对应一个云存储 key，值会 JSON 序列化（单值 ≤1024 字节，
 * 单 Toy 最多 128 个 key —— 大对象请自己拆）。云端读失败（未登录等）时退回本地镜像。
 */
export async function createSaveStore<T extends Record<string, unknown>>(defaults: T): Promise<SaveStore<T>> {
  const keys = Object.keys(defaults)
  const localKey = `${LS_PREFIX}save`
  const data = { ...defaults } as T
  let lastError: unknown = null

  const local = safeParse<Partial<T>>(localStorage.getItem(localKey)) ?? {}
  Object.assign(data, local)
  try {
    const remote = await withBackoff(() => toy().getCloudStorage(keys))
    for (const [k, v] of Object.entries(remote)) {
      const parsed = safeParse(v)
      if (parsed !== undefined) (data as Record<string, unknown>)[k] = parsed
    }
  } catch (err) {
    lastError = err // 未登录或限流：先用本地镜像，玩家照样能玩
  }

  const dirty = new Set<string>()
  let inflight: Promise<void> | null = null

  const store: SaveStore<T> = {
    data,
    get lastError() {
      return lastError
    },
    set(key, value) {
      data[key] = value
      dirty.add(key as string)
      try {
        localStorage.setItem(localKey, JSON.stringify(data))
      } catch {
        /* 隐私模式等 */
      }
    },
    async flush() {
      if (inflight) await inflight
      if (dirty.size === 0) return
      const batch: Record<string, string> = {}
      for (const k of dirty) batch[k] = JSON.stringify((data as Record<string, unknown>)[k])
      dirty.clear()
      inflight = withBackoff(() => toy().setCloudStorage(batch))
        .then(() => {
          lastError = null
        })
        .catch((err) => {
          lastError = err
          Object.keys(batch).forEach((k) => dirty.add(k)) // 下次再试
        })
        .finally(() => {
          inflight = null
        })
      await inflight
    },
  }

  const onHide = () => {
    if (document.visibilityState === 'hidden') void store.flush()
  }
  document.addEventListener('visibilitychange', onHide)
  window.addEventListener('pagehide', () => void store.flush())
  return store
}

function safeParse<T = unknown>(raw: string | null | undefined): T | undefined {
  if (raw == null) return undefined
  try {
    return JSON.parse(raw) as T
  } catch {
    return undefined
  }
}

// ---------------------------------------------------------------------------
// 排行榜：结算时提交一次；榜单读一次缓存，刷新交给用户
// ---------------------------------------------------------------------------

const rankCache = new Map<string, Promise<ToySDK.RankItem[]>>()
const rankInfoCache = new Map<string, Promise<RankInfo>>()

export interface RankInfo {
  /** 当期榜去重参与人数（不受前 100 名限制）；宿主页过旧拿不到时为 null，UI 不显示人数即可。 */
  total: number | null
  list: ToySDK.RankItem[]
}

/**
 * scoreNote：达成说明（角色 / 流派 / 阵容），所有玩家可见，含玩家输入时先过 checkInputSafety。
 * 超过 200 个码点 SDK 会让整次提交失败，这里先截断保住分数；自编码 JSON 请自己控制长度。
 * 榜单有约 3–5 秒缓存：结算后直接展示返回值，不要马上重拉榜单。
 */
export function submitScore(score: number, board = 1, scoreNote?: string) {
  const req: ToySDK.SubmitScoreReq = { board, score: Math.round(score) }
  if (scoreNote) req.scoreNote = Array.from(scoreNote).slice(0, 200).join('')
  return withBackoff(() => toy().submitScore(req))
}

/** withScoreNote 为 true 时每条带 scoreNote（可能是空串），只在要展示说明时传。 */
export function getRankList(board = 1, period: ToySDK.RankPeriod = 'all', limit = 50, refresh = false, withScoreNote = false) {
  const key = `${board}:${period}:${limit}:${withScoreNote}`
  if (refresh || !rankCache.has(key)) {
    const p = withBackoff(() => toy().getRankList({ board, period, limit, withScoreNote }))
    p.catch(() => rankCache.delete(key))
    rankCache.set(key, p)
  }
  return rankCache.get(key)!
}

/** 榜单 + 参与人数（游客可读）。宿主页过旧时 SDK 会 reject unsupported（isSupport 仍可能为 true），这里自动降级成 getRankList。 */
export function getRankInfo(board = 1, period: ToySDK.RankPeriod = 'all', limit = 50, refresh = false, withScoreNote = false): Promise<RankInfo> {
  const key = `${board}:${period}:${limit}:${withScoreNote}`
  if (refresh || !rankInfoCache.has(key)) {
    const fallback = async (): Promise<RankInfo> => ({ total: null, list: await getRankList(board, period, limit, refresh, withScoreNote) })
    const p: Promise<RankInfo> =
      typeof toy().getRankInfo !== 'function'
        ? fallback()
        : withBackoff(() => toy().getRankInfo({ board, period, limit, withScoreNote })).then(
            (r) => ({ total: r.total, list: r.list }),
            (err) => {
              if ((err as { type?: string } | null)?.type !== 'unsupported') throw err
              return fallback()
            },
          )
    p.catch(() => rankInfoCache.delete(key))
    rankInfoCache.set(key, p)
  }
  return rankInfoCache.get(key)!
}

/** 清除当前玩家本人在这些榜位的成绩（每个榜位的总 / 月 / 周 / 日榜一并清，清后可重新提交）。需登录；本地榜单缓存随之作废。 */
export async function clearScore(boards: number[] = [1]): Promise<void> {
  await withBackoff(() => toy().clearScore({ boards }))
  rankCache.clear()
  rankInfoCache.clear()
}

// ---------------------------------------------------------------------------
// 容器：监听 + 切换并确认生效
// ---------------------------------------------------------------------------

/** 监听容器状态；不支持时（Web 端 / 旧客户端）用 window resize 合成一个近似状态。返回取消函数。 */
export async function watchContainer(cb: (s: ToySDK.ToyContainerState) => void): Promise<() => void> {
  if (await supports('onContainerChange')) return toy().onContainerChange(cb)
  const emit = () =>
    cb({
      deviceType: 'unknown',
      viewport: { width: innerWidth, height: innerHeight },
      orientation: innerWidth > innerHeight ? 'landscape' : 'portrait',
      immersive: false,
      safeArea: { top: 0, right: 0, bottom: 0, left: 0 },
      changedFields: ['viewport'],
    })
  emit()
  addEventListener('resize', emit)
  return () => removeEventListener('resize', emit)
}

/**
 * 把 safeArea 写成 CSS 变量 --safe-top / --safe-right / --safe-bottom / --safe-left（px），并随容器变化更新。
 * 新版详情页（2026-12-14 起新上传或更新的 Toy）强制安全区适配：所有 Toy 启动时调一次，
 * 布局里用 padding-top: var(--safe-top, 0px) 这类写法留白，顶部不要放按钮。返回取消函数。
 */
export function applySafeArea(el: HTMLElement = document.documentElement): Promise<() => void> {
  return watchContainer((s) => {
    for (const side of ['top', 'right', 'bottom', 'left'] as const) {
      el.style.setProperty(`--safe-${side}`, `${s.safeArea[side]}px`)
    }
  })
}

/**
 * 切换横竖屏 / 沉浸，并等到 onContainerChange 报告目标状态才算成功。
 * 返回 false 表示不支持或超时未确认（旧客户端），调用方应走旋转自适应兜底。
 * 手机上横屏请同时 immersive: true。
 */
export async function requestContainerMode(mode: ToySDK.SetContainerModeReq, timeoutMs = 2500): Promise<boolean> {
  if (!(await supports('setContainerMode')) || !(await supports('onContainerChange'))) return false
  return new Promise<boolean>((resolve) => {
    let done = false
    const finish = (ok: boolean) => {
      if (done) return
      done = true
      off()
      clearTimeout(timer)
      resolve(ok)
    }
    const off = toy().onContainerChange((s) => {
      const okOrientation = mode.orientation === undefined || mode.orientation === 'auto' || s.orientation === mode.orientation
      const okImmersive = mode.immersive === undefined || s.immersive === mode.immersive
      if (okOrientation && okImmersive) finish(true)
    })
    const timer = setTimeout(() => finish(false), timeoutMs)
    toy().setContainerMode(mode).catch(() => finish(false))
  })
}

// ---------------------------------------------------------------------------
// 跳转探测、保存到相册
// ---------------------------------------------------------------------------

/**
 * 跳转类型探测（带缓存）。live / pgc / article / dynamic / favorite / audio / cheese / game / manga 这 9 类在旧版 App
 * 会抛 unsupported：渲染入口时先探测，不支持就隐藏入口或换成 space 等老类型；点击里再直接 toy().navigate()。
 * 商业类型（shop / creative / item）的探测结果官方文档没有单独说明，调用处仍要 catch。
 */
export function canNavigate(type: ToySDK.NavigateType): Promise<boolean> {
  return supports(`navigate.${type}`)
}

/**
 * 保存图片 / GIF / 视频到系统相册（仅 App）。返回 'saved'，否则返回失败原因：
 * unsupported（Web 端、或老客户端存视频）/ permission_denied / user_cancelled / format_unsupported / too_large /
 * download_failed / write_failed / timeout。老客户端存图片会由 SDK 自动降级走 saveImageToAlbum。
 * 上限：url ≤200MB；base64Data / blob 图片 5MB、视频 20MB。视频优先传 url。
 */
export async function saveMedia(req: ToySDK.SaveMediaReq): Promise<string> {
  if (req.type === 'video' && !(await supports('saveMediaToAlbum'))) return 'unsupported'
  try {
    await toy().saveMediaToAlbum(req)
    return 'saved'
  } catch (err) {
    const e = err as { saveReason?: string; type?: string } | null
    return e?.saveReason ?? e?.type ?? 'write_failed'
  }
}

// ---------------------------------------------------------------------------
// 充电档位、小站站友、身份令牌：都有频率限制，结果在页面内复用
// ---------------------------------------------------------------------------

const chargeCache = new Map<number, Promise<ToySDK.ChargeUnlockResp>>()

/**
 * 充电档位鉴权。minPrice 单位是「分」（6 元 = 600，12 元 = 1200），门槛自己定、不设下限。
 * 同一档位在页面内只查一次并复用；refresh 只在 onChargeUnlockChange 回调里用，不要定时调。
 * 所有 Toy 直接可用（不需要白名单）；预览态返回 status: 'unsupported'。
 */
export function getChargeUnlock(minPrice: number, refresh = false): Promise<ToySDK.ChargeUnlockResp> {
  if (refresh || !chargeCache.has(minPrice)) {
    const p = withBackoff(() => toy().getChargeUnlock({ minPrice }))
    p.then(
      (r) => {
        if (r.status !== 'ok') chargeCache.delete(minPrice) // 没查成的不缓存，留给「重试」按钮
      },
      () => chargeCache.delete(minPrice),
    )
    chargeCache.set(minPrice, p)
  }
  return chargeCache.get(minPrice)!
}

/** 只有 status === 'ok' 且 unlocked 才放行；unavailable / unauthorized / denied / unsupported 一律按未解锁。 */
export function isChargeUnlocked(r: ToySDK.ChargeUnlockResp): boolean {
  return r.status === 'ok' && r.data?.unlocked === true
}

const tribeeCache = new Map<number, Promise<ToySDK.TribeeMembershipStatus>>()

/**
 * 当前玩家是不是某个小站的站友。tribeeId 必须是正整数（数字，不是字符串）；同一小站页面内只查一次。
 * reject（超限 / 查不到 / 预览态 unsupported）不等于「不是站友」，调用方 catch 后提示稍后再试。
 * 返回值可被篡改，只做体验分流。
 */
export function getTribeeStatus(tribeeId: number): Promise<ToySDK.TribeeMembershipStatus> {
  if (!tribeeCache.has(tribeeId)) {
    const p = withBackoff(() => toy().getTribeeMembership({ tribeeId })).then((r) => {
      if (r.status === 'anonymous') tribeeCache.delete(tribeeId) // 登录后要能重新查
      return r.status
    })
    p.catch(() => tribeeCache.delete(tribeeId))
    tribeeCache.set(tribeeId, p)
  }
  return tribeeCache.get(tribeeId)!
}

let identityToken: ToySDK.IdentityTokenResp | null = null

/**
 * 给自建后端用的身份令牌（JWT，默认 10 分钟）。有效期内复用，不要每次请求后端都重新申请。
 * 只有开通了「外部服务访问」能力权限的 Toy 可用，否则 reject unsupported；首次可能弹用户数据确认框，放在点击里调。
 * 令牌必须由后端验签后才可信（公钥与回源接口见 sdk-api.md 的 getIdentityToken）。
 */
export async function getIdentityToken(): Promise<string> {
  if (!identityToken || identityToken.expiresAt - Date.now() / 1000 < 30) {
    identityToken = await withBackoff(() => toy().getIdentityToken())
  }
  return identityToken.token
}

// ---------------------------------------------------------------------------
// AI 对话（llmChat）
// ---------------------------------------------------------------------------

export type LlmResult =
  | { ok: true; content: string; truncated: boolean }
  | { ok: false; code: ToySDK.LlmErrorCode | 'unsupported' | 'unknown'; message: string }

/** 裁到 50 条、20000 字符以内：保留所有 system，从最旧的对话开始丢，最后一条永远保留。 */
function trimMessages(messages: ToySDK.LlmMessage[]): ToySDK.LlmMessage[] {
  const system = messages.filter((m) => m.role === 'system')
  const chat = messages.filter((m) => m.role !== 'system')
  const size = () => [...system, ...chat].reduce((n, m) => n + m.content.length, 0)
  while (chat.length > 1 && (system.length + chat.length > 50 || size() > 20000)) chat.shift()
  return [...system, ...chat]
}

/**
 * 调一次大模型，不抛错，失败返回 { ok: false, code, message }，message 可直接给玩家看。
 * 要作者在发布后台「AI 接口」为本 Toy 打开开关、玩家已登录；预览页不可用。不自动重试（每次都计次数和费用）。
 * 模型输出不经平台审核：必须带 system 约束，渲染用 textContent。
 */
export async function askLlm(
  messages: ToySDK.LlmMessage[],
  opts: { maxTokens?: number; temperature?: number } = {},
): Promise<LlmResult> {
  if (!(await supports('llmChat'))) return { ok: false, code: 'unsupported', message: '当前环境暂不支持 AI 对话' }
  try {
    const r = await toy().llmChat({ messages: trimMessages(messages), ...opts })
    return { ok: true, content: r.content, truncated: r.finishReason === 'length' }
  } catch (err) {
    const e = err as Partial<ToySDK.LlmError> | null
    return { ok: false, code: e?.llmCode ?? 'unknown', message: (e?.llmCode && e.message) || 'AI 暂时不可用，稍后再试' }
  }
}

// ---------------------------------------------------------------------------
// 本地 mock：只求「能跑」，行为近似 Web 端（App 专属能力 isSupport=false）
// ---------------------------------------------------------------------------

function createMockToy(): ToySDK.Toy {
  const ls = {
    get: (k: string) => localStorage.getItem(LS_PREFIX + k),
    set: (k: string, v: string) => localStorage.setItem(LS_PREFIX + k, v),
    del: (k: string) => localStorage.removeItem(LS_PREFIX + k),
  }
  const cloud = (): Record<string, string> => safeParse(ls.get('cloud')) ?? {}
  const query = new URLSearchParams(location.search)
  const appOnly = new Set(['saveImageToAlbum', 'saveMediaToAlbum', 'share', 'sharePicture', 'closeBrowser', 'onContainerChange',
    'getContainerState', 'setContainerMode', 'onPlayerChange', 'getPlayerState', 'setPlayerState', 'onPageClose'])
  const unsupported = (name: string) => () => Promise.reject(Object.assign(new Error(`[ToySDK] mock: ${name} unsupported`), { type: 'unsupported' }))
  const scores = (board: number): Record<string, number> => safeParse(ls.get(`rank${board}`)) ?? {}
  const rankList = (board: number, withNote = false) => {
    const s = scores(board)
    return s.me === undefined ? [] : [{ rank: 1, score: s.me, nickname: '本地玩家', avatar: '', scoreNote: withNote ? (ls.get(`note${board}`) ?? '') : '' }]
  }
  // 充电：?toycharge=<分> 或点一次充电按钮（openChargePanel）即视为已充到该档；清 localStorage 的 toy-mock:charge 复位
  const chargedTier = () => Math.max(Number(query.get('toycharge')) || 0, Number(ls.get('charge')) || 0)
  let chargeLast: number | null = null // 真 SDK 也是按「上次 getChargeUnlock 的 minPrice」重查
  const chargeListeners = new Set<(r: ToySDK.ChargeUnlockResp) => void>()

  const mock = {
    isSupport: async (a: string) => !appOnly.has(a.replace(/^toy\./, '')), // 含 navigate.<type>、getUserProfile.level：Web 端都是 true
    navigate: async (req: unknown) => console.info('[toy mock] navigate', req),
    getQrCode: async () => ({ base64: '', url: location.href }),
    getUserProfile: async () => ({ avatar: '', nickname: '本地玩家', level: 4, toyOpenId: 'mock-open-id' }),
    getIdentityToken: unsupported('getIdentityToken'), // 未开通「外部服务访问」时的表现；联调后端请在正式 Toy 里测
    getTribeeMembership: async ({ tribeeId }: { tribeeId: number }) => {
      if (!Number.isInteger(tribeeId) || tribeeId <= 0) {
        throw Object.assign(new Error('[ToySDK] mock: tribeeId 必须是正整数'), { type: 'invalid_param' })
      }
      return { status: query.get('toytribee') === 'member' ? 'member' : 'not_member' }
    },
    getAuthorProfile: async () => ({ status: 'ok', data: { nickname: '作者（mock）', follower: 0 } }),
    getAuthorVideos: async () => ({ status: 'ok', items: [] }),
    getAuthorRelation: async () => ({
      status: 'ok',
      data: { isFollowing: false, isAuthor: false, isOldFan: false, hasFanMedal: false, isCharging: false },
    }),
    getVideoUserActions: async () => ({ status: 'ok', items: [] }),
    getAuthorVideoRange: async () => ({ items: [], hasMore: false }),
    getAnnualReport: unsupported('getAnnualReport'),  // 本地没有年报：走兜底页
    getChargeUnlock: async ({ minPrice }: { minPrice: number }) => {
      chargeLast = minPrice
      return { status: 'ok', data: { unlocked: chargedTier() >= minPrice } }
    },
    openChargePanel: async ({ minPrice }: { minPrice: number }) => {
      const before = chargeLast !== null && chargedTier() >= chargeLast
      ls.set('charge', String(Math.max(chargedTier(), minPrice)))
      console.info(`[toy mock] openChargePanel：模拟已充电到 ${minPrice} 分档位`)
      const after = chargeLast !== null && chargedTier() >= chargeLast
      if (before !== after) chargeListeners.forEach((cb) => cb({ status: 'ok', data: { unlocked: after } }))
    },
    onChargeUnlockChange: (cb: (r: ToySDK.ChargeUnlockResp) => void) => {
      chargeListeners.add(cb)
      return () => chargeListeners.delete(cb)
    },
    getCloudStorage: async (keys?: string[]) => {
      const all = cloud()
      if (!keys || keys.length === 0) return all
      return Object.fromEntries(keys.filter((k) => k in all).map((k) => [k, all[k]]))
    },
    setCloudStorage: async (items: Record<string, string>) => ls.set('cloud', JSON.stringify({ ...cloud(), ...items })),
    removeCloudStorage: async (keys: string[]) => {
      const all = cloud()
      keys.forEach((k) => delete all[k])
      ls.set('cloud', JSON.stringify(all))
    },
    getSharedStorage: async () => ({}),
    setSharedStorage: async () => {},
    removeSharedStorage: async () => {},
    submitScore: async ({ board = 1, score, scoreNote = '' }: ToySDK.SubmitScoreReq) => {
      if (Array.from(scoreNote).length > 200) {
        throw Object.assign(new Error('[ToySDK] mock: scoreNote 超过 200 个字符'), { type: 'invalid_param' })
      }
      const s = scores(board)
      if (s.me === undefined || score > s.me) ls.set(`note${board}`, scoreNote) // 刷新纪录才更新说明，没带则置空
      s.me = Math.max(s.me ?? -Infinity, score)
      ls.set(`rank${board}`, JSON.stringify(s))
      return { score: s.me }
    },
    getRankList: async ({ board = 1, withScoreNote }: { board?: number; withScoreNote?: boolean } = {}) => rankList(board, withScoreNote),
    getRankInfo: async ({ board = 1, withScoreNote }: { board?: number; withScoreNote?: boolean } = {}) => {
      const list = rankList(board, withScoreNote)
      return { total: list.length, list }
    },
    clearScore: async ({ boards }: { boards?: number[] } = {}) => {
      for (const b of boards && boards.length ? boards : [1]) {
        ls.del(`rank${b}`)
        ls.del(`note${b}`)
      }
    },
    getMyRank: async ({ board = 1, withScoreNote }: { board?: number; withScoreNote?: boolean } = {}) => {
      const [me] = rankList(board, withScoreNote)
      return me ? { ranked: true, rank: 1, score: me.score, scoreNote: me.scoreNote } : { ranked: false, rank: 0, score: 0, scoreNote: '' }
    },
    llmChat: async ({ messages }: ToySDK.LlmChatReq) => {
      const llmCode = query.get('toyllm')
      if (llmCode) throw Object.assign(new Error(`（mock）AI 调用失败：${llmCode}`), { name: 'LlmError', type: 'llm_error', llmCode })
      const last = messages[messages.length - 1]?.content ?? ''
      return { content: `（mock 回复）你说的是：${last.slice(0, 50)}`, finishReason: 'stop', usage: { inputTokens: 0, outputTokens: 0 } }
    },
    checkInputSafety: async () => ({ status: 'ok', passed: true }),
    requestCamera: (o?: MediaStreamConstraints['video']) => navigator.mediaDevices.getUserMedia({ video: o ?? true }),
    requestMicrophone: () => navigator.mediaDevices.getUserMedia({ audio: true }),
    stopMedia: async (s: MediaStream) => s.getTracks().forEach((t) => t.stop()),
    saveImageToAlbum: unsupported('saveImageToAlbum'),
    saveMediaToAlbum: unsupported('saveMediaToAlbum'),
    share: unsupported('share'),
    closeBrowser: unsupported('closeBrowser'),
    getContainerState: unsupported('getContainerState'),
    setContainerMode: unsupported('setContainerMode'),
    onContainerChange: () => () => {},
    sharePicture: unsupported('sharePicture'),
    getPlayerState: unsupported('getPlayerState'),
    setPlayerState: unsupported('setPlayerState'),
    onPlayerChange: () => () => {},
    onPageClose: () => () => {},
  }
  return mock as unknown as ToySDK.Toy
}
