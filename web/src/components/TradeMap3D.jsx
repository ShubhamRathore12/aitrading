import React, { useMemo, useState } from 'react'
import { Canvas } from '@react-three/fiber'
import { Edges, Html, OrbitControls } from '@react-three/drei'
import { sgn } from '../api.js'

const lerp = (a, b, t) => a + (b - a) * t
function color(r) {
  // red for losing cells, amber near zero, green for winning cells
  const t = Math.max(-1, Math.min(1, r / 0.35))
  if (t < 0) return `rgb(${Math.round(lerp(255, 248, -t))},${Math.round(lerp(181, 113, -t))},${Math.round(lerp(71, 113, -t))})`
  return `rgb(${Math.round(lerp(255, 52, t))},${Math.round(lerp(181, 211, t))},${Math.round(lerp(71, 153, t))})`
}

// Each column = one time slice x one entry hour. Height = number of trades, colour = average result.
export default function TradeMap3D({ tensor }) {
  const [hover, setHover] = useState(null)
  const cells = tensor?.cells || []
  const nt = tensor?.times.length || 12, ns = tensor?.slots.length || 4
  const maxN = Math.max(1, ...cells.map((c) => c.n))
  const gx = 0.62, gz = 0.9
  const pos = (c) => [(c.t - (nt - 1) / 2) * gx, 0, (c.s - (ns - 1) / 2) * gz]
  const H = 3.0
  const boxes = useMemo(() => cells.map((c) => ({ ...c, h: Math.max(0.08, (c.n / maxN) * H), col: color(c.r) })), [cells, maxN])
  if (!tensor) return null
  return (
    <Canvas camera={{ position: [6.2, 4.6, 6.4], fov: 40 }} dpr={[1, 2]} onPointerMissed={() => setHover(null)}>
      <ambientLight intensity={0.7} />
      <directionalLight position={[5, 8, 4]} intensity={1.4} />
      <group position={[0, -1.2, 0]}>
        <gridHelper args={[9, 18, '#1f2a3d', '#121a28']} position={[0, -0.001, 0]} />
        {boxes.map((c, i) => {
          const [x, , z] = pos(c)
          return (
            <mesh key={i} position={[x, c.h / 2, z]}
              onPointerOver={(e) => { e.stopPropagation(); setHover(c) }} onPointerOut={() => setHover((h) => (h === c ? null : h))}>
              <boxGeometry args={[gx * 0.78, c.h, gz * 0.7]} />
              <meshStandardMaterial color={c.col} transparent opacity={hover === c ? 0.95 : 0.62} emissive={c.col} emissiveIntensity={hover === c ? 0.6 : 0.2} />
              <Edges color={c.col} threshold={15} />
            </mesh>
          )
        })}
        {hover && (
          <Html position={[pos(hover)[0], hover.h + 0.45, pos(hover)[2]]} center zIndexRange={[10, 0]}>
            <div className="tip3d"><b>{tensor.times[hover.t]}</b> · entries at {tensor.slots[hover.s]}<br />{hover.n} trades · <span className={hover.r > 0 ? 'ok' : 'no'}>{sgn(hover.r)}R avg</span></div>
          </Html>
        )}
        <Html position={[0, 0, (ns / 2) * gz + 0.7]} center><div className="lbl3d big">TIME → ({tensor.times[0]} to {tensor.times[nt - 1]})</div></Html>
        <Html position={[(nt / 2) * gx + 0.4, 0, -(ns / 2) * gz - 0.6]} center><div className="lbl3d big">ENTRY HOUR ↓</div></Html>
        {tensor.slots.map((s, i) => <Html key={s} position={[(nt / 2) * gx + 0.25, 0, (i - (ns - 1) / 2) * gz]} center><div className="lbl3d">{s}</div></Html>)}
        <Html position={[-(nt / 2) * gx - 0.3, H + 0.2, -(ns / 2) * gz]} center><div className="lbl3d big">↑ TRADES</div></Html>
      </group>
      <OrbitControls enableZoom={false} enablePan={false} autoRotate={!hover} autoRotateSpeed={0.5} minPolarAngle={0.5} maxPolarAngle={1.35} />
    </Canvas>
  )
}
