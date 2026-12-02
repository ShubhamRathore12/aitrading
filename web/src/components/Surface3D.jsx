import React, { useMemo } from 'react'
import { Canvas } from '@react-three/fiber'
import { Html, OrbitControls } from '@react-three/drei'
import * as THREE from 'three'
import { sgn } from '../api.js'

// Average R per trade over a grid of two strategy settings. A wide high plateau is robust;
// a lone spike is fragile. The translucent sheet is break-even (0R).
export default function Surface3D({ s }) {
  const W = 5, D = 5, H = 2.2
  const built = useMemo(() => {
    if (!s || s.error) return null
    const nx = s.xs.length, ny = s.ys.length
    const flat = s.z.flat().filter((v) => v != null)
    const zmin = Math.min(...flat), zmax = Math.max(...flat), span = Math.max(1e-6, zmax - zmin)
    const sorted = [...flat].sort((a, b) => a - b)
    const rank = (v) => sorted.findIndex((x) => x >= v) / Math.max(1, sorted.length - 1)
    // heights use the real range so the shape is visible; the break-even sheet sits where 0R falls
    const hy = (v) => ((v - zmin) / span) * H
    const zeroY = hy(0)
    const pos = [], col = [], idx = []
    const c = new THREE.Color()
    const red = new THREE.Color('#f87171'), amber = new THREE.Color('#ffb547'), green = new THREE.Color('#34d399')
    for (let iy = 0; iy < ny; iy++) for (let ix = 0; ix < nx; ix++) {
      const v = s.z[iy][ix] ?? zmin
      pos.push((ix / (nx - 1) - 0.5) * W, hy(v), (iy / (ny - 1) - 0.5) * D)
      // losing settings run red (worst) to amber (least bad); winning ones turn green
      if (v < 0) c.copy(red).lerp(amber, rank(v))
      else c.copy(amber).lerp(green, zmax > 0 ? Math.min(1, 0.35 + v / zmax) : 0)
      col.push(c.r, c.g, c.b)
    }
    for (let iy = 0; iy < ny - 1; iy++) for (let ix = 0; ix < nx - 1; ix++) {
      const a = iy * nx + ix, b = a + 1, d = a + nx, e = d + 1
      idx.push(a, d, b, b, d, e)
    }
    const g = new THREE.BufferGeometry()
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3))
    g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3))
    g.setIndex(idx); g.computeVertexNormals()
    // nearest grid point to the current settings, and the best point
    const near = (arr, v) => arr.reduce((bi, x, i) => (Math.abs(x - v) < Math.abs(arr[bi] - v) ? i : bi), 0)
    const bx = near(s.xs, s.base[s.x_key]), by = near(s.ys, s.base[s.y_key])
    let best = [0, 0]
    s.z.forEach((row, iy) => row.forEach((v, ix) => { if (v != null && v > (s.z[best[1]][best[0]] ?? -1e9)) best = [ix, iy] }))
    const at = (ix, iy) => [(ix / (nx - 1) - 0.5) * W, hy(s.z[iy][ix] ?? zmin), (iy / (ny - 1) - 0.5) * D]
    return { g, zeroY: Math.min(zeroY, H + 0.6), allLose: zmax < 0, base: { p: at(bx, by), v: s.z[by][bx] }, best: { p: at(...best), v: s.z[best[1]][best[0]], x: s.xs[best[0]], y: s.ys[best[1]] } }
  }, [s])
  if (!built) return <p className="muted" style={{ padding: 20 }}>{s?.error || 'Loading…'}</p>
  return (
    <Canvas camera={{ position: [5.4, 4.4, 5.6], fov: 40 }} dpr={[1, 2]}>
      <ambientLight intensity={0.6} />
      <directionalLight position={[4, 8, 3]} intensity={1.6} />
      <group position={[0, -0.6, 0]}>
        <mesh geometry={built.g}><meshStandardMaterial vertexColors side={THREE.DoubleSide} roughness={0.55} metalness={0.1} /></mesh>
        <mesh geometry={built.g}><meshBasicMaterial color="#ffffff" wireframe transparent opacity={0.16} /></mesh>
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, built.zeroY, 0]}><planeGeometry args={[W + 0.4, D + 0.4]} /><meshBasicMaterial color="#9fb6ff" transparent opacity={0.07} side={THREE.DoubleSide} depthWrite={false} /></mesh>
        <Html position={[0, built.zeroY + 0.1, -D / 2 - 0.35]} center><div className="lbl3d">{built.allLose ? 'BREAK-EVEN (0R) · ALL BELOW' : 'BREAK-EVEN (0R)'}</div></Html>
        <mesh position={built.base.p}><sphereGeometry args={[0.1, 16, 16]} /><meshBasicMaterial color="#4f8cff" /></mesh>
        <Html position={[built.base.p[0], built.base.p[1] + 0.5, built.base.p[2]]} center zIndexRange={[10, 0]}>
          <div className="tip3d" style={{ borderColor: '#4f8cff' }}>current settings · <b className={built.base.v > 0 ? 'ok' : 'no'}>{sgn(built.base.v, 3)}R</b></div>
        </Html>
        <mesh position={built.best.p}><sphereGeometry args={[0.09, 16, 16]} /><meshBasicMaterial color="#34d399" /></mesh>
        <Html position={[built.best.p[0], built.best.p[1] + 0.5, built.best.p[2]]} center zIndexRange={[10, 0]}>
          <div className="tip3d" style={{ borderColor: '#34d399' }}>highest point · <b className={built.best.v > 0 ? 'ok' : 'no'}>{sgn(built.best.v, 3)}R</b></div>
        </Html>
        <Html position={[0, -0.2, D / 2 + 0.6]} center><div className="lbl3d big">{s.x_key} →</div></Html>
        <Html position={[-W / 2 - 0.7, -0.2, 0]} center><div className="lbl3d big">{s.y_key} →</div></Html>
      </group>
      <OrbitControls enableZoom={false} enablePan={false} autoRotate autoRotateSpeed={0.5} minPolarAngle={0.35} maxPolarAngle={1.4} />
    </Canvas>
  )
}
