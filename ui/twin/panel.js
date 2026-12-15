import { network, shortest, stats } from './network.mjs'
const el = (tag, cls, text) => {
  const e = document.createElement(tag)
  if (cls) e.className = cls
  if (text) e.textContent = text
  return e
}
const opt = (s, value) => new Option(s, value)
const button = (text, cb) => {
  const e = el('button', '', text)
  e.type = 'button'
  e.onclick = cb
  return e
}
// Crop of the university illustration, without geographic projection.
const coords = (p) => [(p.x + 40) * 1.25, ((p.z + 28.3) * 100) / 56.6]
export function mount(host, { select = () => {}, open = () => {} } = {}) {
  if (!document.querySelector('link[data-twin-css]')) {
    const link = el('link')
    link.rel = 'stylesheet'
    link.href = '/assets/twin.css'
    link.dataset.twinCss = ''
    document.head.append(link)
  }
  const root = el('div', 'td-twin'),
    bar = el('div', 'tw-bar'),
    stage = el('div', 'tw-stage'),
    view = el('div', 'tw-world'),
    flat = el('div', 'tw-flat'),
    tools = el('div', 'tw-tools'),
    status = el('output', 'tw-status')
  const floor = el('select'),
    start = el('select'),
    dest = el('select'),
    routeInfo = el('output'),
    info = el('div', 'tw-info'),
    activity = el('div', 'tw-activity')
  let buildings = [],
    net,
    events = [],
    scene,
    selected = '',
    level = 0,
    mode = '3d',
    night = false,
    dead = false,
    epoch = 0,
    lastRoute = null,
    failed = false
  const cancel = new AbortController()
  const b3 = button('3D 校园', () => switchMode('3d')),
    b2 = button('平面分布', () => switchMode('flat')),
    bn = button('夜景', () => {
      night = !night
      scene?.light(night)
      syncButtons()
    }),
    reset = button('全景', () => choose(''))
  const modes = el('div', 'tw-modes')
  const bg = button('Google 地图', () => switchMode('google'))
  modes.append(b3, b2)
  const google = el('div', 'tw-google'),
    target = el('select'),
    mapSearch = el('a', '', '在 Google 地图搜索 ↗'),
    walk = el('a', '', '步行导航 ↗')
  target.setAttribute('aria-label', '地图目的地')
  target.add(opt('唐岛湾校区', ''))
  target.onchange = () => {
    const name = target.value
    clearRoute()
    choose(name)
  }
  for (const link of [mapSearch, walk]) {
    link.target = '_blank'
    link.rel = 'noopener noreferrer'
  }
  const maps = el('div', 'tw-links')
  maps.append(
    target,
    mapSearch,
    walk,
    el('small', '', '按校名与场馆名称检索，请核对目的地'),
  )
  let embedKey = ''
  function updateGoogle() {
    const routeTarget =
      lastRoute && buildings.find((b) => b.id === lastRoute.end)
    const venue =
      routeTarget?.name ||
      buildings.find((b) => b.name === selected)?.name ||
      ''
    target.value = venue
    const q = [
      '青岛市黄岛区长江西路66号',
      '中国石油大学（华东）唐岛湾校区',
      venue,
    ]
      .join(' ')
      .trim()
    const params = new URLSearchParams({
      api: '1',
      destination: q,
      travelmode: 'walking',
    })
    if (routeTarget)
      params.set(
        'origin',
        q.slice(0, -venue.length) +
          buildings.find((b) => b.id === lastRoute.start).name,
      )
    mapSearch.href =
      'https://www.google.com/maps/search/?' +
      new URLSearchParams({ api: '1', query: q })
    walk.href = 'https://www.google.com/maps/dir/?' + params
    directions.hidden = !lastRoute
    if (lastRoute) directions.href = walk.href
    else directions.removeAttribute('href')
    const active = mode === 'google' && !!embedKey
    flat.hidden = mode === '3d' || active
    zoomBar.hidden = flat.hidden
    google.hidden = !active
    maps.hidden = mode !== 'google'
    if (!active) {
      google.replaceChildren()
      return
    }
    if (google.firstChild?.title === q) return
    const frame = el('iframe')
    frame.title = q
    frame.referrerPolicy = 'strict-origin-when-cross-origin'
    frame.allowFullscreen = true
    frame.src =
      'https://www.google.com/maps/embed/v1/place?' +
      new URLSearchParams({
        key: embedKey,
        q,
        maptype: 'satellite',
        language: 'zh-CN',
      })
    google.replaceChildren(frame)
    status.textContent = 'Google 地图 · 按名称检索'
  }
  const expand = button('放大地图', async () => {
    try {
      if (document.fullscreenElement === root) await document.exitFullscreen()
      else await root.requestFullscreen()
    } catch {
      status.textContent = '当前浏览器未开放全屏'
    }
  })
  const fullscreen = () => {
    expand.textContent =
      document.fullscreenElement === root ? '退出全屏' : '放大地图'
  }
  document.addEventListener('fullscreenchange', fullscreen)
  bar.append(modes, bn, reset, expand)
  const zoomBar = el('div', 'tw-zoom')
  const zoomOut = button('−', () => zoomPlan(-1)),
    zoomIn = button('+', () => zoomPlan(1)),
    fit = button('适配', () => zoomPlan(0))
  zoomOut.setAttribute('aria-label', '缩小导览图')
  zoomIn.setAttribute('aria-label', '放大导览图')
  zoomBar.append(zoomOut, fit, zoomIn)
  let zoom = 1
  function zoomPlan(step) {
    const sheet = flat.querySelector('.tw-sheet')
    if (!sheet) return
    const x =
      (flat.scrollLeft + flat.clientWidth / 2 - sheet.offsetLeft) /
      sheet.offsetWidth
    const y =
      (flat.scrollTop + flat.clientHeight / 2 - sheet.offsetTop) /
      sheet.offsetHeight
    zoom = step ? Math.max(1, Math.min(4, zoom + step)) : 1
    flat.style.setProperty('--magnification', String(zoom))
    zoomOut.disabled = fit.disabled = zoom === 1
    zoomIn.disabled = zoom === 4
    flat.scrollLeft =
      sheet.offsetLeft + x * sheet.offsetWidth - flat.clientWidth / 2
    flat.scrollTop =
      sheet.offsetTop + y * sheet.offsetHeight - flat.clientHeight / 2
  }
  zoomOut.disabled = fit.disabled = true
  stage.append(view, flat, google, status, zoomBar)
  const nav = el('details', 'tw-nav'),
    summary = el('summary', '', '步行路线'),
    form = el('div', 'tw-route')
  function field(title, input) {
    const l = el('label', '', title)
    input.setAttribute('aria-label', title)
    l.append(input)
    return l
  }
  form.append(
    field('起点', start),
    field('目的场馆', dest),
    button('交换起终点', () => {
      const a = start.value
      start.value = dest.value
      dest.value = a
      navigate()
    }),
    button('规划路线', () => navigate()),
    button('清除路线', clearRoute),
    routeInfo,
  )
  const directions = el('a', 'tw-directions', '在 Google 地图查看步行时间 ↗')
  directions.target = '_blank'
  directions.rel = 'noopener noreferrer'
  directions.hidden = true
  routeInfo.setAttribute('aria-live', 'polite')
  form.append(directions)
  nav.append(summary, form)
  mapSearch.className = 'venue-search'
  mapSearch.target = '_blank'
  mapSearch.rel = 'noopener noreferrer'
  tools.append(field('楼层示意', floor), mapSearch)
  root.append(bar, stage, maps, tools, info, activity)
  host.replaceChildren(root)
  const search = el('input'),
    time = el('input')
  search.type = 'search'
  search.placeholder = '搜索活动或场馆'
  time.type = 'datetime-local'
  const filter = el('details', 'tw-filter')
  filter.append(
    el('summary', '', '筛选场次'),
    field('活动或场馆', search),
    field('时段起点（1 小时）', time),
  )
  root.insertBefore(filter, activity)
  search.oninput = time.oninput = () => render()
  const caption = el(
    'small',
    'tw-caption',
    '唐岛湾校区示意图，仅供查看活动分布。外部地图按名称搜索，请核对目的地。',
  )
  root.append(caption)
  function syncButtons() {
    for (const [b, pressed] of [
      [b3, mode === '3d'],
      [b2, mode === 'flat'],
      [bg, mode === 'google'],
      [bn, night],
    ])
      b.setAttribute('aria-pressed', String(pressed))
    bn.textContent = night ? '白天' : '夜景'
    bn.hidden = mode !== '3d'
    bn.disabled = mode !== '3d'
    view.hidden = mode !== '3d'
    updateGoogle()
  }
  function plan() {
    const sx = flat.scrollLeft,
      sy = flat.scrollTop
    flat.replaceChildren()
    if (!buildings.length) return
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
    svg.setAttribute('viewBox', '0 0 100 100')
    svg.setAttribute('preserveAspectRatio', 'none')
    if (lastRoute) {
      const line = document.createElementNS(svg.namespaceURI, 'polyline')
      line.setAttribute(
        'points',
        lastRoute.points.map((p) => coords(p).join(',')).join(' '),
      )
      svg.append(line)
    }
    const sheet = el('div', 'tw-sheet')
    sheet.append(svg)
    const scroll = el('div', 'tw-scroll')
    scroll.append(sheet)
    flat.append(scroll)
    flat.scrollTo(sx, sy)
    for (const b of buildings) {
      const pin = button(b.name, () => choose(b.name))
      pin.className = 'tw-flatpin'
      pin.setAttribute('aria-pressed', String(b.name === selected))
      const [x, y] = coords(b)
      pin.style.left = x + '%'
      pin.style.top = y + '%'
      pin.dataset.id = b.id
      sheet.append(pin)
    }
  }
  function choose(name) {
    focus(name)
    select(name)
  }
  function focus(name) {
    if (name !== selected) {
      selected = name || ''
      level = 0
      floor.value = '0'
    }
    const b = buildings.find((b) => b.name === selected)
    if (b) dest.value = b.id
    if (lastRoute && lastRoute.end !== dest.value) {
      lastRoute = null
      routeInfo.textContent = ''
      scene?.route()
    }
    updateGoogle()
    scene?.fly(selected, level)
    render()
    plan()
    if (!flat.hidden && zoom > 1 && b) {
      const pin = flat.querySelector('[data-id="' + b.id + '"]')
      if (pin)
        flat.scrollTo(
          pin.offsetParent.offsetLeft + pin.offsetLeft - flat.clientWidth / 2,
          pin.offsetParent.offsetTop + pin.offsetTop - flat.clientHeight / 2,
        )
    }
    if (!name && !flat.hidden) zoomPlan(0)
  }
  function render() {
    floor.disabled = !buildings.some(
      (b) => b.name === selected && ['hall', 'library'].includes(b.kind),
    )
    if (floor.disabled) {
      level = 0
      floor.value = '0'
    }
    activity.replaceChildren()
    const rows = events.filter((e) => !selected || e.place === selected)
    const detail = level ? ' · ' + level + 'F' : ''
    info.textContent = (selected || '全校场馆') + detail
    if (selected) {
      const m = stats(events, selected)
      info.textContent +=
        '　进行中 ' +
        m.active.length +
        ' 场 · 累计签到 ' +
        m.arrived +
        ' 人' +
        (m.capacity
          ? ' · 名额占用 ' +
            Math.round(m.ratio * 100) +
            '% · 余票 ' +
            m.remaining
          : '')
    }
    const hour = time.value ? new Date(time.value).getTime() / 1000 : 0
    const needle = search.value.trim()
    const list = rows.filter(
      (e) =>
        (!level || e.floor_no === level) &&
        (!needle || e.title.includes(needle) || e.place.includes(needle)) &&
        (!hour || (e.starts < hour + 3600 && e.ends > hour)),
    )
    if (level) {
      const missing = rows.filter((e) => !e.floor_no).length
      activity.append(
        el(
          'small',
          '',
          missing
            ? '有 ' + missing + ' 场活动尚未登记楼层。'
            : '本层已登记 ' + list.length + ' 场活动。',
        ),
      )
    }
    for (const e of list.slice().sort((a, b) => a.starts - b.starts)) {
      const row = el('div', 'tw-event')
      const locate = button(e.title, () => choose(e.place))
      locate.title = '定位到' + e.place
      row.append(
        locate,
        el(
          'span',
          '',
          e.place +
            (e.floor_no ? ' · ' + e.floor_no + 'F' : '') +
            (e.room_name ? ' · ' + e.room_name : ''),
        ),
        button('详情', () => open(e.id)),
      )
      activity.append(row)
    }
    if (!list.length) activity.append(el('small', '', '暂无对应场次'))
  }
  function clearRoute() {
    lastRoute = null
    scene?.route()
    routeInfo.textContent = ''
    updateGoogle()
    plan()
  }
  function navigate() {
    const r = net && shortest(net, start.value, dest.value)
    if (!r) return
    if (start.value === dest.value) {
      clearRoute()
      routeInfo.textContent = '起点与目的场馆相同'
      return
    }
    lastRoute = { ...r, start: start.value, end: dest.value }
    choose('')
    scene?.route(r.points)
    const stops = r.points
      .map((p) => buildings.find((b) => b.id === p.id)?.name)
      .filter(Boolean)
    routeInfo.textContent = '示意路线 · ' + stops.join(' → ')
    if (mode === 'google' && embedKey) switchMode('flat')
  }
  floor.onchange = () => {
    level = Number(floor.value)
    updateGoogle()
    scene?.fly(selected, level)
    render()
  }
  start.onchange = dest.onchange = clearRoute
  floor.add(opt('整栋', '0'))
  for (let i = 1; i <= 3; i++) floor.add(opt(i + 'F', String(i)))
  async function switchMode(next) {
    mode = next
    syncButtons()
    const seq = ++epoch
    scene?.destroy()
    scene = null
    if (next === 'google') {
      plan()
      if (!embedKey) {
        status.textContent = '校方导览图 · 下方可打开 Google 地图'
        try {
          const r = await fetch('/api/maps/config', { signal: cancel.signal })
          if (!r.ok) return
          const config = await r.json()
          if (dead || seq !== epoch) return
          embedKey = config.embedKey || ''
          updateGoogle()
        } catch {
          /* Name-based links remain available. */
        }
      }
      return
    }
    if (next === 'flat') {
      status.textContent = failed ? 'WebGL 2 不可用 · 平面导览' : '平面导览'
      plan()
      return
    }
    status.textContent = '正在载入校园模型…'
    if (!buildings.length) return
    try {
      const mod = await import('./engine.js')
      if (dead || seq !== epoch) return
      scene = mod.createScene(view, buildings, {
        select: choose,
        onFail: () => {
          failed = true
          switchMode('flat')
        },
        onPerformance: ({ fps, low, draws }) => {
          status.textContent = low ? '节能模式' : ''
          status.title = draws + ' 次绘制调用'
        },
      })
      failed = false
      scene.metrics(events)
      scene.light(night)
      if (selected) scene.fly(selected, level)
      scene.route(lastRoute?.points)
      status.textContent = ''
      view.dataset.ready = 'true'
    } catch (err) {
      if (!dead && seq === epoch) {
        failed = true
        switchMode('flat')
      }
    }
  }
  const api = {
    update(rows) {
      events = Array.isArray(rows) ? rows : []
      scene?.metrics(events)
      render()
    },
    focus,
    destroy() {
      dead = true
      epoch++
      document.removeEventListener('fullscreenchange', fullscreen)
      cancel.abort()
      clearInterval(timer)
      scene?.destroy()
      host.replaceChildren()
    },
  }
  const timer = setInterval(() => {
    if (!document.hidden) {
      scene?.metrics(events)
      render()
    }
  }, 30000)
  syncButtons()
  fetch('/assets/tangdao.json', { signal: cancel.signal })
    .then((r) => {
      if (!r.ok) throw Error()
      return r.json()
    })
    .then((data) => {
      if (dead) return
      buildings = data.buildings
      net = network(buildings)
      buildings.forEach((b) => {
        target.add(opt(b.name, b.name))
        start.add(opt(b.name, b.id))
        dest.add(opt(b.name, b.id))
      })
      dest.selectedIndex = 1
      if (selected) {
        const b = buildings.find((b) => b.name === selected)
        if (b) dest.value = b.id
      }
      render()
      switchMode(mode)
    })
    .catch(() => {
      if (!dead) status.textContent = '场馆资料载入失败，请重新打开地图'
    })
  return api
}
