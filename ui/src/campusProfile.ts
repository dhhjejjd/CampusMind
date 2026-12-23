export type CampusProfileName = 'standard' | 'blind-review' | 'competition-demo'

export type CampusProfile = {
  label: string
  brand: string
  campus: string
  documentTitle: string
  venueAliases: Record<string, string>
  showSchoolName: boolean
  showSourceLinks: boolean
}

const fallback: Record<CampusProfileName, CampusProfile> = {
  standard: {
    label: '校园模式',
    brand: '知行校园',
    campus: '唐岛湾校区',
    documentTitle: '知行校园 · 校园工作台',
    venueAliases: {},
    showSchoolName: true,
    showSourceLinks: true,
  },
  'blind-review': {
    label: '匿名评审',
    brand: '知行校园',
    campus: '示范校园',
    documentTitle: '知行校园 · 匿名评审演示',
    venueAliases: {
      '体育馆': '示范体育馆',
      '田径场': '示范运动场',
      '图书馆总馆': '示范学习中心',
      '图书馆东馆': '示范学习分馆',
      '讲堂群': '示范讲堂',
      '南教楼': '示范教学楼',
    },
    showSchoolName: false,
    showSourceLinks: false,
  },
  'competition-demo': {
    label: '竞赛演示',
    brand: '知行校园',
    campus: '示范校园',
    documentTitle: '知行校园 · 竞赛演示',
    venueAliases: {
      '体育馆': '示范体育馆',
      '田径场': '示范运动场',
      '图书馆总馆': '示范学习中心',
      '图书馆东馆': '示范学习分馆',
      '讲堂群': '示范讲堂',
      '南教楼': '示范教学楼',
    },
    showSchoolName: false,
    showSourceLinks: false,
  },
}

let current: CampusProfile = fallback.standard
let activeName: CampusProfileName = 'standard'

function normalizeProfileName(value: unknown): CampusProfileName | undefined {
  return value === 'standard' || value === 'blind-review' || value === 'competition-demo' ? value : undefined
}

function explicitName(): CampusProfileName | undefined {
  if (typeof window === 'undefined') return undefined
  const query = new URLSearchParams(window.location.search).get('profile')
  const stored = window.localStorage.getItem('campus-profile')
  const injected = (window as any).__CAMPUS_PROFILE__
  return normalizeProfileName(query || stored || injected)
}

export async function loadCampusProfile() {
  let requested = explicitName() || 'standard'
  try {
    const response = await fetch('/assets/campus-profile.json', { cache: 'no-store' })
    if (!response.ok) throw new Error('profile')
    const config = await response.json()
    requested = explicitName() || normalizeProfileName(config.default) || requested
    const selected = config.profiles?.[requested]
    if (selected && typeof selected === 'object') {
      current = { ...fallback[requested], ...selected }
    } else current = fallback[requested]
    activeName = requested
  } catch {
    current = fallback[requested]
    activeName = requested
  }
  if (typeof document !== 'undefined') {
    document.documentElement.dataset.campusProfile = activeName
    document.title = current.documentTitle
  }
  return current
}

export function campusProfile() {
  return current
}

export function profileName() {
  return activeName
}

export function isBlindReview() {
  return activeName === 'blind-review' || activeName === 'competition-demo'
}

export function brandName() {
  return current.brand
}

export function campusLabel() {
  return current.campus
}

export function displayVenue(name: string) {
  return Object.prototype.hasOwnProperty.call(current.venueAliases,name) ? current.venueAliases[name] : name
}

// Only format rendered labels. Route keys, coordinates, forms and POST bodies stay canonical.
export function displayCopy(text: string) {
  if (!isBlindReview() || !text) return text
  return text.replace(/体育馆|田径场|图书馆总馆|图书馆东馆|讲堂群|南教楼/g,
    (key, offset) => text.slice(offset - 2, offset) === '示范' ? key : displayVenue(key))
}
