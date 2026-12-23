<script setup lang="ts">
import { computed, ref } from 'vue'
import JourneyChoices from '../../ui/src/components/JourneyChoices.vue'
import { walk, type Geo } from '../../ui/src/services/geo'
import type { Stop } from '../../ui/src/services/journey'
const locations = ['教学楼', '运动馆', '书院', '报告厅']
const places = [
  [54, 60],
  [122, 195],
  [255, 61],
  [323, 196],
  [122, 120],
  [255, 120],
]
const base = [
  [0, 4],
  [1, 4],
  [4, 5],
  [5, 2],
  [5, 3],
  [1, 3],
]
const resetIndex = ref(0)
const scenario = ref('X'),
  closed = ref(false),
  change = ref(false),
  cancel = ref(false),
  finish = ref(14 * 60),
  seat = ref(true)
const data = computed<Geo>(() => ({
  points: Object.fromEntries(
    places.map(([x, y], i) => [i + 1, [x * 3, y * 3]]),
  ),
  roads: base
    .filter((_, i) => i !== 2 || !closed.value)
    .map(([a, b]) => [a + 1, b + 1, 'path']),
  pois: locations.map((name, i) => ({
    name,
    id: i + 1,
    anchor: i + 1,
    pos: [0, 0],
    gap: 0,
  })),
  green: [],
  buildings: [],
  boundary: [],
}))
const distance = (a: string, b: string) => walk(data.value, a, b, false)?.meters
const bridge = computed(() => {
  const [src, dst] = [locations[1], locations[2]]
  const meters = distance(src, dst)
  const seconds = meters == null ? 0 : Math.ceil(meters / 1.2)
  return meters == null ? '暂无可核实路线' : meters + ' 米，步行约 ' +
    Math.floor(seconds / 60) + ' 分 ' + seconds % 60 + ' 秒'
})
const start = Date.parse('2027-01-09T00:00:00+08:00') / 1000
function event(
  id: number,
  title: string,
  loc: number,
  a: number,
  b: number,
  blocked = '',
): Stop {
  return {
    id,
    title: id ? '#'+id+' '+title : title,
    place: locations[loc],
    starts: start + a * 60,
    ends: start + b * 60,
    fixed: id === 0,
    blocked,
  }
}
const items = computed(() => [
  event(0, '课程设计', 0, 780, finish.value),
  event(1, '摄影构图工作坊', 1, 855, 900, cancel.value ? '主办方已取消' : ''),
  event(2, '智能检索讲座', 3, 860, 918, seat.value ? '' : '当前无余位'),
  event(3, '影像叙事与阅读', 2, 920, 970),
  event(4, '摄影作品点评', change.value ? 0 : 1, scenario.value === 'Y' ? 987 : 985, 1030),
  event(5, '开源项目交流', 3, 935, 990),
  event(6, '书院夜读', 2, 1045, 1110),
])
function reset() {
  resetIndex.value++
  scenario.value = 'X'
  closed.value = change.value = cancel.value = false
  finish.value = 840
  seat.value = true
}
</script>
<template>
  <header><strong>CampusMind</strong><span>行程实验室　 /　 合成演示</span></header>
  <main>
    <div class="intro">
      <div>
        <small>周六　·　1 月 9 日</small>
        <h1>下课后，去哪儿？</h1>
      </div>
      <p>
        试着锁定一场活动，再改变下课时间。系统会保留你的选择，遇到赶不上的场次会说明原因。
      </p>
    </div>
    <div class="layout">
      <aside>
        <div class="head">
          <h2>调整情境</h2>
          <button @click="reset">还原情境</button>
        </div>
        <svg
          viewBox="0 0 380 240"
          role="img"
          aria-label="四处场馆的合成步行路网，虚线代表封闭"
        >
          <rect width="380" height="240" fill="#ece9dc" rx="14" />
          <path d="M0 183Q70 95 173 183T380 170V240H0Z" fill="#d5dfc3" />
          <path
            d="M192 0 Q146 78 212 144T217 245"
            fill="none"
            stroke="#b5d1de"
            stroke-width="19"
          />
          <g v-for="([a, b], i) in base" :key="i">
            <line
              :x1="places[a][0]"
              :y1="places[a][1]"
              :x2="places[b][0]"
              :y2="places[b][1]"
              :stroke="i === 2 && closed ? '#913518' : '#fff'"
              :stroke-dasharray="i === 2 && closed ? '6 8' : ''"
              stroke-width="8"
              stroke-linecap="round"
            />
          </g>
          <g
            v-for="(name, i) in locations"
            :key="name"
            :transform="'translate(' + places[i].join(' ') + ')'"
          >
            <circle r="8" fill="#993b21" stroke="white" stroke-width="3" />
            <text text-anchor="middle" y="-16" font-size="15">{{ name }}</text>
          </g>
        </svg>
        <div class="bridge" aria-live="polite" :data-closed="closed">
          <strong>{{ closed ? '中央步桥封闭，需绕行' : '中央步桥通行' }}</strong>
          <small>运动馆 ↔ 书院　{{ bridge }}</small>
        </div>
        <label
          >下课时间<select v-model.number="finish">
            <option :value="840">14:00</option>
            <option :value="850">14:10</option>
            <option :value="870">14:30</option>
          </select></label
        >
        <label>场景
          <select aria-label="场景" v-model="scenario">
            <option value="X">X · 点评 16:25</option>
            <option value="Y">Y · 点评 16:27</option>
          </select>
        </label>
        <label
          ><input type="checkbox" v-model="closed" />中央步桥临时关闭</label
        >
        <label
          ><input type="checkbox" v-model="change" />摄影点评改到教学楼</label
        >
        <label
          ><input type="checkbox" v-model="cancel" />摄影构图工作坊取消</label
        >
        <label
          ><input type="checkbox" v-model="seat" />智能检索讲座仍有余位</label
        >
      </aside>
      <section>
        <h2>比较可行行程</h2>
        <JourneyChoices
          :key="resetIndex"
          :items="items"
          :locations="locations"
          :distance="distance"
          demo
        />
      </section>
    </div>
    <footer>
      离线试验 ·
      全部场次、日期和距离均为合成样例。调整不会产生报名、授权或真实通知。
    </footer>
  </main>
</template>
<style>
* {
  box-sizing: border-box;
}
body {
  margin: 0;
  background: #faf9f4;
  color: #302b28;
  font:
    16px/1.5 system-ui,
    'Microsoft YaHei',
    sans-serif;
}
main,
header {
  max-width: 1120px;
  margin: auto;
  padding: 0 5%;
}
header,
.head,
.intro {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
header {
  padding-block: 20px;
  border-bottom: 1px solid #ded9cb;
}
header strong {
  font-size: 22px;
  letter-spacing: -1px;
}
header span,
small,
footer {
  font-size: 13px;
  color: #695c50;
}
.intro {
  padding-block: 30px;
}
.intro p {
  max-width: 390px;
  color: #675b53;
}
h1 {
  letter-spacing: -1px;
  font-size: clamp(27px, 4vw, 42px);
  margin: 4px 0;
}
h2 {
  font-size: 20px;
  margin: 0 0 15px;
}
.layout {
  display: grid;
  grid-template-columns: 35% 1fr;
  gap: 6%;
}
.head button {
  border: 0;
  background: transparent;
  color: #873722;
  cursor: pointer;
  margin-bottom: 12px;
}
.bridge {
  padding: 8px 0 12px;
  border-bottom: 1px solid #ded9cb;
}
.bridge strong {
  display: block;
  font-size: 15px;
  color: #3d5838;
}
.bridge[data-closed="true"] strong {
  color: #953514;
}
aside label {
  border-bottom: 1px solid #e6e2d9;
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 12px 0;
}
aside input {
  accent-color: #963a22;
  width: 17px;
  height: 17px;
}
aside select {
  font: inherit;
  margin-left: auto;
  background: white;
  border: 1px solid #c8c0b3;
  border-radius: 6px;
  padding: 5px;
}
footer {
  padding: 26px 0;
}
svg {
  width: 100%;
}
@media (max-width: 740px) {
  .layout {
    display: block;
  }
  .intro {
    display: block;
    padding-block: 16px;
  }
  .intro p {
    margin: 6px 0;
  }
  aside {
    margin-bottom: 24px;
  }
  aside svg {
    max-height: 190px;
    display: block;
  }
  aside label {
    padding: 7px 0;
  }
}
@media (max-width: 400px) {
  header { padding-block: 14px; }
  header span { white-space: nowrap; letter-spacing: 0; font-size: 12px; }
  header strong { font-size: 20px; }
  .journey .variants button { padding-inline: 5px; }
  .journey .variants span { font-size: 12px; text-wrap: balance; }
}
</style>
