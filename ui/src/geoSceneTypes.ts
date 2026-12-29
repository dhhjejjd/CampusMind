import type { XY } from './geo'
import type { VenueStat } from './venueStats'

export type { VenueStat } from './venueStats'
export type SceneOptions = { stats?: VenueStat[]; onModelState?: (state: 'loading' | 'ready' | 'fallback') => void }
export type SceneController = {
  focus: (name: string) => void
  setRoute: (path: XY[]) => void
  updateStats: (next: VenueStat[]) => void
  tourRoute: () => void
  dispose: () => void
}
