// City 2063 - web viewer. Loads city.glb (one merged mesh per material) and rebuilds
// the Blender look with WebGL shaders: lit window grids, neon, tin shacks, the smog
// lid over the slums, desert, sky, sun / moon. Blender coordinates are kept (Z up).
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

THREE.Object3D.DEFAULT_UP.set(0, 0, 1);
const $ = (id) => document.getElementById(id);
const loadText = $('load-text');

let info;
try {
  info = await (await fetch('city.json')).json();
} catch (e) {
  loadText.textContent = 'The city data could not be loaded. Check your connection and reload the page.';
  loadText.classList.add('error');
  throw e;
}
const v3 = (a) => new THREE.Vector3(a[0], a[1], a[2]);
const col = (a) => new THREE.Color(a[0], a[1], a[2]);

// ---------------------------------------------------------------------------
// renderer, scene, camera
// ---------------------------------------------------------------------------
const canvas = $('view');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, logarithmicDepthBuffer: true,
                                           powerPreference: 'high-performance' });
const mobile = matchMedia('(pointer: coarse)').matches;
renderer.setPixelRatio(Math.min(devicePixelRatio, mobile ? 1.25 : 1.75));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.85;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = mobile ? THREE.PCFShadowMap : THREE.PCFSoftShadowMap;
renderer.shadowMap.autoUpdate = false;           // the city never moves: draw shadows once

let fitW = 0, fitH = 0;           // canvas size the renderer was last fitted to
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(40, innerWidth / innerHeight || 1.6, 0.5, 40000);
let lens = 35;                    // focal length of the current view, refitted when the screen turns
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.zoomToCursor = true;
controls.maxDistance = 12000;
controls.minDistance = 1;
controls.rotateSpeed = 0.6;
controls.screenSpacePanning = false;
controls.listenToKeyEvents(window);

// ---------------------------------------------------------------------------
// shared shader code: noise, the city outline and the smog lid
// ---------------------------------------------------------------------------
const waves = info.edge_waves;
const U = {
  uNight: { value: 0 },
  uCityR: { value: info.city_r },
  uWaveK: { value: new THREE.Vector4(...waves.map((w) => w[0])) },
  uWaveA: { value: new THREE.Vector4(...waves.map((w) => w[1])) },
  uWaveP: { value: new THREE.Vector4(...waves.map((w) => w[2])) },
  uHazeH: { value: info.haze_height },
  uSpill: { value: info.smog_spill },
  uSunDir: { value: v3(info.sun_direction).normalize() },
  uSmogCol: { value: new THREE.Color() },
  uSmogDens: { value: 0.012 },
  uSeep: { value: col(info.seep_color) },
};

const COMMON = /* glsl */`
uniform float uNight, uCityR, uHazeH, uSpill, uSmogDens;
uniform vec4 uWaveK, uWaveA, uWaveP;
uniform vec3 uSunDir, uSmogCol, uSeep;
float hash13(vec3 p3) { p3 = fract(p3 * .1031); p3 += dot(p3, p3.zyx + 31.32); return fract((p3.x + p3.y) * p3.z); }
vec3 hash33(vec3 p3) { p3 = fract(p3 * vec3(.1031, .1030, .0973)); p3 += dot(p3, p3.yxz + 33.33);
  return fract((p3.xxy + p3.yxx) * p3.zyx); }
float vnoise(vec3 p) {
  vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(hash13(i), hash13(i + vec3(1, 0, 0)), f.x), mix(hash13(i + vec3(0, 1, 0)), hash13(i + vec3(1, 1, 0)), f.x), f.y),
             mix(mix(hash13(i + vec3(0, 0, 1)), hash13(i + vec3(1, 0, 1)), f.x), mix(hash13(i + vec3(0, 1, 1)), hash13(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}
float fbm(vec3 p) { float s = 0.0, a = 0.5; for (int i = 0; i < 4; i++) { s += a * vnoise(p); p *= 2.03; a *= 0.5; } return s / 0.9375; }
// 0 at the centre, 1 where the slums end (same ragged outline as edge_radius() in Blender)
float cityT(vec2 p) {
  vec4 w = uWaveA * sin(uWaveK * atan(p.y, p.x) + uWaveP);
  return length(p) / (uCityR * (1.0 + w.x + w.y + w.z + w.w));
}
float smogMask(vec2 p) { float t = cityT(p); return mix(1.0, uSpill, smoothstep(0.88, 1.15, t)) * (1.0 - smoothstep(1.2, 1.7, t)); }
// how much smog lies between the camera and a point (the lid is everything below uHazeH)
float smogPath(vec3 a, vec3 b) {
  float H = uHazeH;
  if (a.z > H && b.z > H) return 0.0;
  if (a.z > H) a = mix(b, a, (H - b.z) / (a.z - b.z));
  if (b.z > H) b = mix(a, b, (H - a.z) / (b.z - a.z));
  float m = 0.0;
  for (int i = 0; i < 5; i++) {
    vec3 q = mix(a, b, (float(i) + 0.5) / 5.0);
    m += smogMask(q.xy) * mix(1.4, 1.0, clamp(q.z / (0.5 * H), 0.0, 1.0)) * (1.0 - smoothstep(0.8 * H, H, q.z));
  }
  return 1.0 - exp(-uSmogDens * distance(a, b) * m / 5.0);
}
// by day the smog lid blocks the sun over the slums (a crisp shade line at its edge)
float sunShade(vec3 p) {
  if (p.z > uHazeH) return 0.0;
  vec3 q = p + uSunDir * ((uHazeH - p.z) / uSunDir.z);
  return smogMask(q.xy);
}
varying vec3 vWPos;
varying vec3 vWNor;
varying vec2 vRand;
`;

// Patch a three.js material: our varyings + COMMON, then material-specific snippets.
function patch(mat, { uniforms = {}, defines = {}, diffuse = '', rough = '', metal = '', emissive = '', lit = true }) {
  mat.defines = { ...(mat.defines || {}), ...defines };
  mat.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, U, uniforms);
    const decl = Object.keys(uniforms).map((k) => {
      const v = uniforms[k].value;
      const t = v.isColor || v.isVector3 ? 'vec3' : v.isVector4 ? 'vec4' : 'float';
      return `uniform ${t} ${k};`;
    }).join('\n');
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', `#include <common>
        #ifndef USE_COLOR
        attribute vec4 color;
        #endif
        varying vec3 vWPos; varying vec3 vWNor; varying vec2 vRand;`)
      .replace('#include <project_vertex>', `#include <project_vertex>
        vWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;
        vWNor = ${lit ? 'normalize(mat3(modelMatrix) * objectNormal)' : 'vec3(0.0, 0.0, 1.0)'};
        vRand = color.rg;`);
    let fs = sh.fragmentShader
      .replace('#include <common>', `#include <common>\n${COMMON}\n${decl}`)
      .replace('#include <color_fragment>', `#include <color_fragment>\n${diffuse}`)
      .replace('#include <opaque_fragment>',
               'outgoingLight = mix(outgoingLight, uSmogCol, smogPath(cameraPosition, vWPos));\n#include <opaque_fragment>');
    if (lit) {
      fs = fs
        .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>\n${rough}`)
        .replace('#include <metalnessmap_fragment>', `#include <metalnessmap_fragment>\n${metal}`)
        .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>\n${emissive}`)
        .replace('#include <aomap_fragment>', `
          float shd = (1.0 - uNight) * sunShade(vWPos) * 0.85;
          reflectedLight.directDiffuse *= 1.0 - shd;
          reflectedLight.directSpecular *= 1.0 - shd;
          reflectedLight.indirectDiffuse *= 1.0 - 0.7 * shd;
          reflectedLight.indirectSpecular *= 1.0 - 0.7 * shd;
          reflectedLight.indirectDiffuse += diffuseColor.rgb * uSeep * 0.25 * shd;
          #include <aomap_fragment>`);
    }
    sh.fragmentShader = fs;
  };
  return mat;
}

// ---------------------------------------------------------------------------
// materials, rebuilt from the settings each Blender material was made with
// ---------------------------------------------------------------------------
const emissionScaled = [];   // [uniform, night value, day value]
const DAY_EMISSION = { Wall_Lamp: 1.5, Wall_Slit: 1.0, Gate_Warning: 3.0 };

function facade(p) {
  const uniforms = {
    uWallDark: { value: col(p.wall_dark) }, uWallLight: { value: col(p.wall_light) },
    uRough: { value: p.rough }, uFloorH: { value: p.floor_h }, uColW: { value: p.col_w },
    uWin: { value: new THREE.Vector4(...p.win) }, uLitRatio: { value: p.lit_ratio },
    uWinStrength: { value: p.win_strength },
    uPal0: { value: col(p.palette[0]) }, uPal1: { value: col(p.palette[1]) }, uPal2: { value: col(p.palette[2]) },
    uGlass: { value: col(p.glass) }, uSkyGlow: { value: p.sky_glow },
    uBand: { value: col(p.band || [0, 0, 0]) }, uBandEvery: { value: p.band_every },
    uEmisScale: { value: 1 },
  };
  if (p.sky_glow) emissionScaled.push([uniforms.uEmisScale, 1, 0.45]);
  const defines = {};
  if (p.windows) defines.WINDOWS = 1;
  if (p.band) defines.BAND = 1;
  const m = new THREE.MeshStandardMaterial({ metalness: p.metallic, roughness: p.rough });
  return patch(m, {
    uniforms, defines,
    diffuse: `
      float n1 = fbm(vWPos * 0.35);
      vec3 wallCol = mix(uWallDark, uWallLight, smoothstep(0.3, 0.7, n1 * (0.7 + vRand.x * 0.6)));
      float wallRough = n1 * 0.25 + uRough - 0.12;
      float fMask = 0.0;
      vec3 fEmis = vec3(0.0);
      #ifdef WINDOWS
        vec3 N = normalize(vWNor);
        float u = (vWPos.x + vWPos.y) / uColW, v = vWPos.z / uFloorH;
        float fu = fract(u), fv = fract(v), mid = (uWin.x + uWin.y) * 0.5;
        float panes = step(uWin.x, fu) * step(fu, uWin.y) * step(uWin.z, fv) * step(fv, uWin.w);
        float mullion = step(mid - 0.02, fu) * step(fu, mid + 0.02);
        fMask = step(abs(N.z), 0.5) * panes * (1.0 - mullion) * step(0.3, vWPos.z);
        vec3 r = hash33(vec3(floor(u), floor(v), vRand.x * 100.0));
        float lit = fMask * step(1.0 - uLitRatio, r.x);
        vec3 pal = r.y < 0.5 ? uPal0 : (r.y < 0.85 ? uPal1 : uPal2);
        float ceil_ = mix(0.45, 1.2, clamp((fv - uWin.z) / (uWin.w - uWin.z), 0.0, 1.0));
        fEmis = pal * lit * (r.z + 0.4) * uWinStrength * ceil_;
        fEmis += uGlass * (fMask - lit) * mix(0.35, 1.0, clamp(vWPos.z / 450.0, 0.0, 1.0)) * uSkyGlow;
      #endif
      #ifdef BAND
        fEmis += uBand * step(fract(vWPos.z / (uFloorH * uBandEvery)), 0.04) * 4.0;
      #endif
      diffuseColor.rgb = mix(wallCol, uGlass, fMask);`,
    rough: 'roughnessFactor = mix(wallRough, 0.06, fMask);',
    emissive: 'totalEmissiveRadiance = fEmis * uEmisScale;',
  });
}

function emission(name, p) {
  const uStrength = { value: p.strength };
  if (DAY_EMISSION[name] !== undefined) emissionScaled.push([uStrength, p.strength, DAY_EMISSION[name]]);
  const m = new THREE.MeshBasicMaterial({ color: col(p.color), transparent: p.transparent > 0 });
  return patch(m, {
    lit: false,
    uniforms: { uStrength, uHolo: { value: p.pattern ? 1 : 0 }, uAlpha: { value: 1 - p.transparent } },
    diffuse: `
      float s = uStrength * (vRand.x * 1.2 + 0.4);
      if (uHolo > 0.5) s *= 0.3 + 0.8 * (0.5 + 0.5 * sin(vWPos.z * 9.0 + 4.0 * vnoise(vWPos * 0.8)));
      diffuseColor.rgb *= s;
      diffuseColor.a = uAlpha;`,
  });
}

function tin() {
  return patch(new THREE.MeshStandardMaterial({ metalness: 0.5, roughness: 0.55 }), {
    diffuse: `
      float k = floor(vRand.x * 5.0);
      vec3 pc = k < 1.0 ? vec3(0.3, 0.1, 0.04) : k < 2.0 ? vec3(0.08, 0.16, 0.25) : k < 3.0 ? vec3(0.27, 0.06, 0.04)
              : k < 4.0 ? vec3(0.08, 0.17, 0.09) : vec3(0.2);
      float rib = 0.82 + 0.18 * sin((vWPos.x + vWPos.y) * 12.566);
      diffuseColor.rgb = pc * (fbm(vWPos * 0.8) * 0.9 + 0.3) * rib;`,
  });
}

function wet(p) {
  return patch(new THREE.MeshStandardMaterial({ color: col(p.color), metalness: 0.6, roughness: 0.3 }), {
    rough: 'roughnessFactor = mix(0.02, 0.45, smoothstep(0.45, 0.55, fbm(vWPos * 0.08)));',
  });
}

function concrete() {
  return patch(new THREE.MeshStandardMaterial({ roughness: 0.9 }), {
    diffuse: `
      vec3 c = mix(vec3(0.05, 0.046, 0.04), vec3(0.19, 0.17, 0.145), smoothstep(0.32, 0.68, fbm(vWPos * 0.09)));
      c *= mix(0.35, 1.0, smoothstep(0.4, 0.62, vnoise(vec3(vWPos.xy * 0.35, vWPos.z * 0.012))));
      c *= step(0.18, mod(vWPos.z, 6.0)) * 0.55 + 0.45;
      c = mix(c, vec3(0.42, 0.3, 0.19), clamp(0.75 * (1.0 - vWPos.z / 9.0), 0.0, 0.75));
      diffuseColor.rgb = c;`,
  });
}

function desert() {
  return patch(new THREE.MeshStandardMaterial({ roughness: 0.9 }), {
    diffuse: `
      float g = vRand.x;
      float toDirt = clamp(g * 2.0, 0.0, 1.0), toSand = clamp(g * 2.0 - 1.0, 0.0, 1.0);
      vec3 dirt = mix(vec3(0.025, 0.02, 0.016), vec3(0.13, 0.095, 0.065), smoothstep(0.35, 0.65, fbm(vWPos * 0.12)));
      float tn = fbm(vWPos * 0.006);
      vec3 sand = tn < 0.52 ? mix(vec3(0.13, 0.055, 0.022), vec3(0.27, 0.13, 0.05), smoothstep(0.3, 0.52, tn))
                            : mix(vec3(0.27, 0.13, 0.05), vec3(0.36, 0.2, 0.085), smoothstep(0.52, 0.75, tn));
      float near = 1.0 - smoothstep(40.0, 260.0, distance(cameraPosition, vWPos));
      float rip = sin((vWPos.x * 0.6 + 1.2 * vnoise(vWPos * 0.25)) * 6.2832);
      sand *= 1.0 + 0.12 * rip * near;
      diffuseColor.rgb = mix(mix(vec3(0.012, 0.012, 0.016), dirt, toDirt), sand, toSand);
      float wetRough = mix(0.02, 0.45, smoothstep(0.45, 0.55, fbm(vWPos * 0.08)));`,
    rough: 'roughnessFactor = mix(wetRough, 0.92, toDirt);',
    metal: 'metalnessFactor = mix(0.6, 0.0, toDirt);',
  });
}

function materialFor(name) {
  const p = info.materials[name];
  if (name === 'Wall_Concrete') return concrete();
  if (name === 'Desert_Ground') return desert();
  if (!p) return patch(new THREE.MeshStandardMaterial({ color: 0x555555 }), {});
  if (p.kind === 'facade') return facade(p);
  if (p.kind === 'emission') return emission(name, p);
  if (p.kind === 'tin') return tin();
  if (p.kind === 'wet') return wet(p);
  return patch(new THREE.MeshStandardMaterial({ color: 0x555555 }), {});
}

// ---------------------------------------------------------------------------
// sky: day gradient with sun and drifting clouds, or night with stars and moon
// ---------------------------------------------------------------------------
function skyMaterial(withSmog) {
  return new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, depthTest: false, fog: false,
    uniforms: {
      ...U,
      uSmogOn: { value: withSmog ? 1 : 0 },
      uDayZen: { value: col(info.sky_zenith) }, uDayHor: { value: col(info.sky_horizon) },
      uNightZen: { value: col(info.night_zenith) }, uNightHor: { value: col(info.night_horizon) },
      uMoonDir: { value: v3(info.moon_direction).normalize() },
    },
    vertexShader: /* glsl */`
      varying vec3 vDir;
      void main() {
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vDir = wp.xyz - cameraPosition;
        gl_Position = projectionMatrix * viewMatrix * wp;
        gl_Position.z = gl_Position.w * 0.99999;
      }`,
    fragmentShader: /* glsl */`
      ${COMMON.replace(/varying[^\n]*\n/g, '')}
      uniform float uSmogOn;
      uniform vec3 uDayZen, uDayHor, uNightZen, uNightHor, uMoonDir;
      varying vec3 vDir;
      void main() {
        vec3 d = normalize(vDir);
        float h = clamp(d.z / 0.6, 0.0, 1.0);
        vec3 day = mix(uDayHor, uDayZen, pow(h, 0.4));
        vec2 cp = d.xy / (d.z + 0.08) * 1.5;
        float cloud = smoothstep(0.6, 0.85, fbm(vec3(cp, 0.0))) * smoothstep(0.02, 0.2, d.z);
        day = mix(day, vec3(1.0, 0.97, 0.93) * 1.2, cloud * 0.4);
        float sd = max(dot(d, uSunDir), 0.0);
        day += vec3(1.0, 0.95, 0.85) * (step(0.99996, sd) * 60.0 + pow(sd, 12.0) * 0.5);
        if (d.z < 0.0) day = mix(uDayHor, vec3(0.38, 0.25, 0.14), smoothstep(0.0, -0.2, d.z));

        vec3 night = h < 0.15 ? mix(uNightHor, vec3(0.008, 0.01, 0.025), h / 0.15)
                              : mix(vec3(0.008, 0.01, 0.025), uNightZen, (h - 0.15) / 0.85);
        vec3 sp = d * 350.0;
        vec3 cell = floor(sp), rnd = hash33(cell);
        float star = step(0.65, rnd.x) * pow(rnd.y, 3.0) * 6.0
                   * (1.0 - smoothstep(0.0, 0.12, length(fract(sp) - rnd)))
                   * smoothstep(0.02, 0.15, d.z);
        float md = max(dot(d, uMoonDir), 0.0);
        night += vec3(0.85, 0.9, 1.0) * (star + step(0.99978, md) * 12.0 + pow(md, 400.0) * 0.3);
        if (d.z < 0.0) night = uNightHor * 0.5;

        vec3 c = mix(day, night, uNight);
        if (uSmogOn > 0.5) c = mix(c, uSmogCol, smogPath(cameraPosition, cameraPosition + d * 3000.0));
        gl_FragColor = vec4(c, 1.0);
      }`,
  });
}
const sky = new THREE.Mesh(new THREE.SphereGeometry(30000, 48, 24), skyMaterial(true));
sky.frustumCulled = false;
sky.renderOrder = -1;
scene.add(sky);

// image-based lighting from the same sky (no smog), rebuilt when day/night changes
const pmrem = new THREE.PMREMGenerator(renderer);
const envScene = new THREE.Scene();
const envSkyMat = skyMaterial(false);
envScene.add(new THREE.Mesh(new THREE.SphereGeometry(50, 32, 16), envSkyMat));

// ---------------------------------------------------------------------------
// sun / moon
// ---------------------------------------------------------------------------
const key = new THREE.DirectionalLight(0xffffff, 7);
key.castShadow = true;
key.shadow.mapSize.set(mobile ? 2048 : 4096, mobile ? 2048 : 4096);
Object.assign(key.shadow.camera, { left: -900, right: 900, top: 900, bottom: -900, near: 100, far: 7000 });
key.shadow.bias = -0.0004;
key.shadow.normalBias = 0.6;
scene.add(key, key.target);

// ---------------------------------------------------------------------------
// post: bloom makes the neon glow
// ---------------------------------------------------------------------------
const composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType }));
composer.addPass(new RenderPass(scene, camera));
const bloom = new UnrealBloomPass(new THREE.Vector2(256, 256), 0.8, 0.45, 1.0);
composer.addPass(bloom);
composer.addPass(new OutputPass());
composer.setPixelRatio(renderer.getPixelRatio());

let dirty = true;
function setTime(night) {
  U.uNight.value = night ? 1 : 0;
  U.uSmogCol.value.set(...(night ? [0.07, 0.05, 0.12] : [0.025, 0.017, 0.011]));
  U.uSmogDens.value = night ? 0.011 : 0.02;
  for (const [u, n, d] of emissionScaled) u.value = night ? n : d;
  if (night) {
    key.color.set(...info.moon_color);
    key.intensity = 2.4;
    key.position.copy(v3(info.moon_direction).normalize().multiplyScalar(3000));
  } else {
    key.color.setRGB(1.0, 0.95, 0.88);
    key.intensity = 7;
    key.position.copy(v3(info.sun_direction).normalize().multiplyScalar(3000));
  }
  scene.fog = new THREE.Fog(night ? 0x05070d : new THREE.Color(...info.sky_horizon).multiplyScalar(1.05), 2500, 16000);
  if (scene.environment) scene.environment.dispose();
  scene.environment = pmrem.fromScene(envScene, 0, 0.1, 100).texture;
  scene.environmentIntensity = night ? 1.0 : 0.6;
  bloom.strength = night ? 0.55 : 0.3;
  bloom.radius = night ? 0.35 : 0.4;
  bloom.threshold = night ? 1.6 : 2.5;
  renderer.shadowMap.needsUpdate = true;
  $('day').setAttribute('aria-pressed', String(!night));
  $('night').setAttribute('aria-pressed', String(night));
  dirty = true;
}
$('day').onclick = () => setTime(false);
$('night').onclick = () => setTime(true);
addEventListener('keydown', (e) => { if (e.key === 'n' || e.key === 'N') setTime(!U.uNight.value); });

// ---------------------------------------------------------------------------
// camera views from the Blender scene
// ---------------------------------------------------------------------------
// a 36 mm sensor across the longer side of the screen, like Blender's auto sensor fit,
// so a phone held upright sees the same height of the scene instead of a fisheye
function lensToFov(mm) {
  const half = Math.atan(18 / mm);
  const v = camera.aspect >= 1 ? 2 * Math.atan(Math.tan(half) / camera.aspect) : 2 * half;
  return THREE.MathUtils.radToDeg(Math.min(v, 1.9));
}
function orbitPoint(pos, fwd) {
  // aerial views orbit the spot on the ground they look at; eye-level views a point ahead
  if (fwd.z < -0.05) {
    const t = (30 - pos.z) / fwd.z;
    if (t > 0 && t < 5000) return pos.clone().addScaledVector(fwd, t);
  }
  return pos.clone().addScaledVector(fwd, pos.z < 15 ? 35 : 120);
}
const views = info.cameras.map((c) => {
  const pos = v3(c.pos);
  const fwd = v3(c.target).sub(pos).normalize();
  return { label: c.name.replace(/^Cam_\d+_/, '').replace(/_/g, ' '), pos, target: orbitPoint(pos, fwd), lens: c.lens };
});

let tween = null, current = 0;
const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');
function goTo(i, instant = false) {
  current = (i + views.length) % views.length;
  const v = views[current];
  const buttons = nav.querySelectorAll('button');
  buttons.forEach((b, j) => b.setAttribute('aria-current', String(current === j)));
  buttons[current].scrollIntoView({ inline: 'center', block: 'nearest', behavior: instant ? 'instant' : 'smooth' });
  lens = v.lens;
  const to = { pos: v.pos.clone(), target: v.target.clone(), fov: lensToFov(lens) };
  if (instant || reduceMotion.matches) {
    tween = null;
    camera.position.copy(to.pos); controls.target.copy(to.target); camera.fov = to.fov;
    camera.updateProjectionMatrix();
    dirty = true;
    return;
  }
  tween = { t0: performance.now(), from: { pos: camera.position.clone(), target: controls.target.clone(), fov: camera.fov }, to };
}
const nav = $('views');
views.forEach((v, i) => {
  const b = document.createElement('button');
  b.textContent = v.label;
  b.onclick = () => goTo(i);
  nav.appendChild(b);
});
$('prev').onclick = () => goTo(current - 1);
$('next').onclick = () => goTo(current + 1);
// a mouse wheel over the strip scrolls it sideways
nav.addEventListener('wheel', (e) => {
  if (Math.abs(e.deltaY) <= Math.abs(e.deltaX)) return;
  nav.scrollLeft += e.deltaY;
  e.preventDefault();
}, { passive: false });
controls.addEventListener('start', () => { tween = null; });
controls.addEventListener('change', () => { dirty = true; });

// ---------------------------------------------------------------------------
// load the city
// ---------------------------------------------------------------------------
const draco = new DRACOLoader().setDecoderPath('https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/libs/draco/gltf/');
const loader = new GLTFLoader().setDRACOLoader(draco);
const gltf = await loader.loadAsync('city.glb', (e) => {
  const total = e.total || 12.5e6;
  const f = Math.min(1, e.loaded / total);
  $('load-bar').style.transform = `scaleX(${f.toFixed(3)})`;
  loadText.textContent = f < 1 ? `Loading the city  ${(e.loaded / 1e6).toFixed(1)} / ${(total / 1e6).toFixed(1)} MB`
                               : 'Lighting the streets';
}).catch((e) => {
  loadText.textContent = 'The city could not be loaded. Check your connection and reload the page.';
  loadText.classList.add('error');
  throw e;
});
gltf.scene.traverse((o) => {
  if (!o.isMesh) return;
  const name = o.material.name || o.name;
  o.material = materialFor(name);
  // the terrain, roads and wall were built face by face in Blender, which renders both
  // sides; their winding faces down here, so draw both sides
  if (/^(Desert_|Wall_Concrete)/.test(name)) o.material.side = THREE.DoubleSide;
  const glow = info.materials[name] && info.materials[name].kind === 'emission';
  o.castShadow = !glow && name !== 'Desert_Ground';
  o.receiveShadow = !glow;
  o.frustumCulled = name !== 'Desert_Ground';
  // once a buffer is on the GPU its copy in JavaScript is dead weight (about 200 MB):
  // dropping it keeps phones from running out of memory
  if (!o.geometry.boundingSphere) o.geometry.computeBoundingSphere();
  for (const a of [...Object.values(o.geometry.attributes), o.geometry.index]) {
    if (a) a.onUpload(function () { this.array = null; });
  }
});
scene.add(gltf.scene);

fit();
setTime(false);
const start = views.findIndex((v) => v.label === 'Wide Aerial');
goTo(start < 0 ? 0 : start, true);

// compile everything before the loader fades out, so the first frames don't stutter
fit();
await renderer.compileAsync(scene, camera);
if (fitW) composer.render();
$('loader').classList.add('done');

// keep the drawing buffer the size of the canvas (it can start at 0 x 0 in a hidden tab)
function fit() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h || (w === fitW && h === fitH)) return;
  fitW = w; fitH = h;
  camera.aspect = w / h;
  if (!tween) camera.fov = lensToFov(lens);
  camera.updateProjectionMatrix();
  renderer.setSize(w, h, false);
  composer.setSize(w, h);
  dirty = true;
}

window.city = { THREE, U, scene, renderer, key, bloom, setTime, redraw: () => { dirty = true; } };   // for the browser console
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
renderer.setAnimationLoop(() => {
  if (tween) {
    const t = Math.min(1, (performance.now() - tween.t0) / 1600);
    const k = ease(t);
    camera.position.lerpVectors(tween.from.pos, tween.to.pos, k);
    controls.target.lerpVectors(tween.from.target, tween.to.target, k);
    camera.fov = THREE.MathUtils.lerp(tween.from.fov, tween.to.fov, k);
    camera.updateProjectionMatrix();
    dirty = true;
    if (t >= 1) tween = null;
  }
  fit();
  const moved = controls.update();
  if (camera.position.z < 1.0) { camera.position.z = 1.0; }
  if (moved || dirty) {
    sky.position.copy(camera.position);
    composer.render();
    dirty = false;
  }
});
