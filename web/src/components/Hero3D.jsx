import React, { useMemo, useRef } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import { Html, OrbitControls } from '@react-three/drei'
import * as THREE from 'three'
import { Icon } from './ui.jsx'
import { STAGES } from '../content.js'

const RING = 4.1

function gearGeometry(teeth, rOut, rIn, hole, depth) {
  const s = new THREE.Shape()
  const n = teeth * 4
  for (let j = 0; j <= n; j++) {
    const a = (j / n) * Math.PI * 2
    const r = j % 4 < 2 ? rOut : rIn
    const p = [Math.cos(a) * r, Math.sin(a) * r]
    j ? s.lineTo(...p) : s.moveTo(...p)
  }
  const h = new THREE.Path(); h.absarc(0, 0, hole, 0, Math.PI * 2, true); s.holes.push(h)
  const g = new THREE.ExtrudeGeometry(s, { depth, bevelEnabled: true, bevelSize: 0.03, bevelThickness: 0.03, bevelSegments: 1 })
  g.center()
  return g
}

function Gear({ position, teeth = 14, size = 1, speed = 0.3, color = '#2b6cff' }) {
  const ref = useRef()
  const geo = useMemo(() => gearGeometry(teeth, size, size * 0.84, size * 0.32, 0.22), [teeth, size])
  const edges = useMemo(() => new THREE.EdgesGeometry(geo, 30), [geo])
  useFrame((_, dt) => { ref.current.rotation.z += dt * speed })
  return (
    <group ref={ref} position={position} rotation={[-Math.PI / 2, 0, 0]}>
      <mesh geometry={geo}><meshStandardMaterial color="#0b1a33" metalness={0.7} roughness={0.35} emissive={color} emissiveIntensity={0.25} /></mesh>
      <lineSegments geometry={edges}><lineBasicMaterial color={color} transparent opacity={0.9} /></lineSegments>
    </group>
  )
}

function Core({ running }) {
  const ico = useRef(), pts = useRef(), halo = useRef()
  const points = useMemo(() => {
    const arr = new Float32Array(420 * 3)
    for (let i = 0; i < 420; i++) {
      const v = new THREE.Vector3().randomDirection().multiplyScalar(Math.cbrt(Math.random()) * 0.95)
      arr.set([v.x, v.y, v.z], i * 3)
    }
    return arr
  }, [])
  useFrame((st, dt) => {
    const k = running ? 2.2 : 1
    ico.current.rotation.y += dt * 0.25 * k; ico.current.rotation.x += dt * 0.1 * k
    pts.current.rotation.y -= dt * 0.15 * k
    const s = 1 + Math.sin(st.clock.elapsedTime * (running ? 5 : 2)) * 0.06
    halo.current.scale.setScalar(s)
  })
  const col = running ? '#ff9a3c' : '#2dd4ef'
  return (
    <group position={[0, 0.9, 0]}>
      <mesh ref={ico}><icosahedronGeometry args={[1.05, 1]} /><meshBasicMaterial color={col} wireframe transparent opacity={0.55} /></mesh>
      <points ref={pts}>
        <bufferGeometry><bufferAttribute attach="attributes-position" count={420} array={points} itemSize={3} /></bufferGeometry>
        <pointsMaterial color={running ? '#ffd08a' : '#7ff0c6'} size={0.045} sizeAttenuation transparent opacity={0.95} />
      </points>
      <mesh ref={halo}><sphereGeometry args={[0.55, 32, 32]} /><meshBasicMaterial color={col} transparent opacity={0.18} blending={THREE.AdditiveBlending} /></mesh>
      <mesh><sphereGeometry args={[1.5, 32, 32]} /><meshBasicMaterial color={col} transparent opacity={0.05} blending={THREE.AdditiveBlending} /></mesh>
    </group>
  )
}

function Ring({ running }) {
  const dots = useRef([])
  const N = 14
  useFrame((st) => {
    const t = st.clock.elapsedTime * (running ? 0.35 : 0.12)
    dots.current.forEach((d, i) => { if (!d) return; const a = t + (i / N) * Math.PI * 2; d.position.set(Math.cos(a) * RING, 0, Math.sin(a) * RING) })
  })
  return (
    <group>
      <mesh rotation={[Math.PI / 2, 0, 0]}><torusGeometry args={[RING, 0.012, 8, 200]} /><meshBasicMaterial color="#4f8cff" transparent opacity={0.6} /></mesh>
      <mesh rotation={[Math.PI / 2, 0, 0]}><torusGeometry args={[RING * 0.62, 0.008, 8, 160]} /><meshBasicMaterial color="#4f8cff" transparent opacity={0.25} /></mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.02, 0]}><ringGeometry args={[RING - 0.25, RING + 0.25, 128]} /><meshBasicMaterial color="#4f8cff" transparent opacity={0.05} side={THREE.DoubleSide} /></mesh>
      {Array.from({ length: N }).map((_, i) => (
        <mesh key={i} ref={(el) => (dots.current[i] = el)}><sphereGeometry args={[0.05, 12, 12]} /><meshBasicMaterial color={running ? '#ffb547' : '#9fd8ff'} /></mesh>
      ))}
    </group>
  )
}

function Node({ s, i, n, live, active, done, onClick }) {
  const a = -Math.PI / 2 + (i / n) * Math.PI * 2
  const pos = [Math.cos(a) * RING, 0, Math.sin(a) * RING]
  return (
    <group position={pos}>
      <mesh><sphereGeometry args={[0.11, 16, 16]} /><meshBasicMaterial color={active ? '#ff9a3c' : `#${{ blue: '4f8cff', purple: 'a78bfa', cyan: '2dd4ef', orange: 'ff9a3c', green: '34d399' }[s.color]}`} /></mesh>
      <mesh><sphereGeometry args={[0.24, 16, 16]} /><meshBasicMaterial color={active ? '#ff9a3c' : '#4f8cff'} transparent opacity={0.18} blending={THREE.AdditiveBlending} /></mesh>
      <Html center position={[0, 0.75, 0]} zIndexRange={[20, 0]}>
        <div className={`node-card ${active ? 'active' : ''} ${done ? 'done' : ''}`} style={{ '--c': `var(--${s.color})` }} onClick={onClick}>
          <div className="t"><Icon name={s.icon} size={16} />{s.t}<i /></div>
          <div className="w">{s.w}</div>
          <div className="l">{live}</div>
        </div>
      </Html>
    </group>
  )
}

export default function Hero3D({ liveText, activeStage, doneStages, running }) {
  return (
    <Canvas camera={{ position: [0, 9.2, 7.6], fov: typeof window !== "undefined" && window.innerWidth < 700 ? 74 : 50 }} dpr={[1, 2]} gl={{ antialias: true, alpha: true }}>
      <ambientLight intensity={0.5} />
      <pointLight position={[0, 4, 0]} intensity={30} color="#4f8cff" />
      <pointLight position={[3, 2, 4]} intensity={20} color={running ? '#ff9a3c' : '#2dd4ef'} />
      <group position={[0, -0.4, 0]}>
        <Ring running={running} />
        <Core running={running} />
        <Gear position={[-1.55, 0.15, 0.6]} teeth={12} size={0.75} speed={running ? 1.2 : 0.35} />
        <Gear position={[1.65, 0.15, 0.55]} teeth={14} size={0.85} speed={running ? -1.0 : -0.3} color="#2dd4ef" />
        <Gear position={[0.05, -0.15, 1.65]} teeth={10} size={0.55} speed={running ? 1.5 : 0.45} color="#a78bfa" />
        {STAGES.map((s, i) => (
          <Node key={s.k} s={s} i={i} n={STAGES.length} live={liveText(s.k)}
            active={activeStage === s.k} done={doneStages.includes(s.k)}
            onClick={() => document.getElementById(s.section)?.scrollIntoView({ behavior: 'smooth' })} />
        ))}
      </group>
      <OrbitControls enableZoom={false} enablePan={false} minPolarAngle={0.45} maxPolarAngle={1.05} autoRotate={!running} autoRotateSpeed={0.25} />
    </Canvas>
  )
}
