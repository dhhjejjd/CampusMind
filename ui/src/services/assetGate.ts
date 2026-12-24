export type AssetGate = {
  readonly disposed: boolean
  accept<T>(asset: T, mount: (asset: T) => void, release: (asset: T) => void): boolean
  dispose(): void
}

export function createAssetGate(): AssetGate {
  let disposed = false
  return {
    get disposed() { return disposed },
    accept<T>(asset: T, mount: (asset: T) => void, release: (asset: T) => void) {
      if (disposed) {
        release(asset)
        return false
      }
      mount(asset)
      return true
    },
    dispose() { disposed = true },
  }
}

export function loadGatedAsset<A>(
  loader: { load(url: string, onLoad: (asset: A) => void): unknown },
  url: string,
  gate: AssetGate,
  mount: (asset: A) => void,
  release: (asset: A) => void,
) {
  loader.load(url, asset => { gate.accept(asset, mount, release) })
}
