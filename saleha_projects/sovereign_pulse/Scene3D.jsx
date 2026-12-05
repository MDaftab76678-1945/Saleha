import React, { useRef } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { OrbitControls, Float, MeshDistortMaterial, Text } from '@react-three/drei';
import { XR, VRButton } from '@react-three/xr';

function SpatialCard({ position, title, value }) {
  const meshRef = useRef();
  useFrame((state) => {
    meshRef.current.rotation.y = Math.sin(state.clock.elapsedTime * 0.5) * 0.1;
  });

  return (
    <Float speed={2} rotationIntensity={0.2} floatIntensity={0.5} position={position}>
      <mesh ref={meshRef}>
        <roundedBoxGeometry args={[2.5, 1.6, 0.1, 4, 0.05]} />
        <meshPhysicalMaterial 
          color="#0f172a" 
          transmission={0.9} 
          roughness={0.1} 
          thickness={0.5} 
          ior={1.5} 
        />
      </mesh>
      <Text position={[0, 0.3, 0.08]} fontSize={0.18} color="#38bdf8" anchorX="center">
        {title}
      </Text>
      <Text position={[0, -0.2, 0.08]} fontSize={0.32} color="#ffffff" anchorX="center" fontWeight="bold">
        {value}
      </Text>
    </Float>
  );
}

export default function SpatialScene() {
  return (
    <>
      <VRButton />
      <Canvas camera={{ position: [0, 0, 5], fov: 60 }} style={{ background: '#030712', height: '100vh' }}>
        <XR>
          <ambientLight intensity={0.5} />
          <pointLight position={[10, 10, 10]} intensity={1.5} color="#38bdf8" />
          <SpatialCard position={[-1.8, 0, 0]} title="REVENUE MRR" value="$184,920" />
          <SpatialCard position={[1.8, 0, 0]} title="ACTIVE NODES" value="250 SWARM" />
          <OrbitControls enableZoom={true} />
        </XR>
      </Canvas>
    </>
  );
}
