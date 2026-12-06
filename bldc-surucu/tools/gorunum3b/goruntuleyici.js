// Kartın 3 boyutlu görüntüleyicisi. Hiçbir kitaplık kullanmaz; tarayıcının WebGL2 desteğiyle çalışır.
// Veriler aynı HTML dosyasının içindedir (sahne.py gömer): "sahne" JSON'u ve DOKU görüntüleri.
// Eksenler: x sağa, y kartın üst kenarına doğru (KiCad'in y ekseninin tersi), z karttan yukarı. Birim mm.
"use strict";
(function () {
  const S = JSON.parse(document.getElementById("sahne").textContent);
  const cv = document.getElementById("c");
  const gl = cv.getContext("webgl2", { antialias: true, alpha: false, preserveDrawingBuffer: true });
  if (!gl) {
    document.body.innerHTML = "<p style='padding:24px'>Bu tarayıcı WebGL2 desteklemiyor; 3B görünüm açılamadı.</p>";
    return;
  }
  const W = S.kart.en, H = S.kart.boy, T = S.kart.kalinlik;
  const ARKA = [0.914, 0.925, 0.937];              // arka plan (sRGB)
  const dogrusal = (c) => Math.pow(c, 2.2);

  // ------------------------------------------------------------------ yardımcılar
  function coz(s) {
    const b = atob(s), u = new Uint8Array(b.length);
    for (let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i);
    return u.buffer;
  }
  function carp(a, b) {                              // 4x4, sütun öncelikli
    const o = new Float32Array(16);
    for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) {
      o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] + a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3];
    }
    return o;
  }
  const nokta = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const capraz = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  function birim(a) { const l = Math.hypot(a[0], a[1], a[2]); return [a[0] / l, a[1] / l, a[2] / l]; }
  function bakis(goz, sag, yukari, ileri) {
    return new Float32Array([sag[0], yukari[0], -ileri[0], 0, sag[1], yukari[1], -ileri[1], 0, sag[2], yukari[2], -ileri[2], 0,
      -nokta(sag, goz), -nokta(yukari, goz), nokta(ileri, goz), 1]);
  }
  function perspektif(fovy, oran, yakin, uzak) {
    const f = 1 / Math.tan(fovy / 2);
    return new Float32Array([f / oran, 0, 0, 0, 0, f, 0, 0, 0, 0, (uzak + yakin) / (yakin - uzak), -1, 0, 0, 2 * uzak * yakin / (yakin - uzak), 0]);
  }
  function dik(l, r, b, t, n, f) {
    return new Float32Array([2 / (r - l), 0, 0, 0, 0, 2 / (t - b), 0, 0, 0, 0, -2 / (f - n), 0,
      -(r + l) / (r - l), -(t + b) / (t - b), -(f + n) / (f - n), 1]);
  }

  // ------------------------------------------------------------------ malzemeler
  function malzeme(ad, oz) {
    const d = oz.diffuseColor || [0.5, 0.5, 0.5];
    const metal = (/^(PIN|MET)/.test(ad) || oz.metal) ? 1 : 0;
    const parlak = oz.shininess ? oz.shininess[0] : 0.3;
    let puruz = metal ? 0.34 : Math.min(0.9, Math.max(0.32, 0.85 - 0.5 * parlak));
    if (/^(GLASS|LED)/.test(ad)) puruz = 0.18;
    return { renk: d.map(dogrusal), metal: metal, puruz: puruz, alfa: 1 - (oz.transparency ? oz.transparency[0] : 0) };
  }
  const MALZ = {};
  for (const ad in S.malzeme) MALZ[ad] = malzeme(ad, S.malzeme[ad]);
  MALZ._KENAR = { renk: [0.56, 0.50, 0.30].map(dogrusal), metal: 0, puruz: 0.8, alfa: 1 };
  MALZ._KAPLAMA = { renk: [0.81, 0.81, 0.78].map(dogrusal), metal: 1, puruz: 0.36, alfa: 1 };

  // ------------------------------------------------------------------ geometri
  // Her malzeme için bütün parçalar tek bir köşe dizisinde toplanır (konum + normal).
  const say = {};
  const MODEL = {};
  for (const ad in S.model) {
    MODEL[ad] = S.model[ad].ag.map((a) => ({
      malzeme: a.malzeme, n: a.ucgen_say * 3,
      nokta: new Float32Array(coz(a.nokta)), normal: new Int8Array(coz(a.normal)),
    }));
  }
  for (const p of S.parca) for (const a of MODEL[p.model]) say[a.malzeme] = (say[a.malzeme] || 0) + a.n;
  const AG = {};                                     // malzeme -> {konum, normal, dolu}
  for (const ad in say) AG[ad] = { konum: new Float32Array(say[ad] * 3), normal: new Float32Array(say[ad] * 3), dolu: 0 };
  const sinir = [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity];   // bütün sahnenin kutusu
  for (const p of S.parca) {
    const a = p.aci * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
    const k = [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity];
    for (const m of MODEL[p.model]) {
      const g = AG[m.malzeme];
      let o = g.dolu * 3;
      for (let i = 0; i < m.n * 3; i += 3, o += 3) {
        const x = m.nokta[i], y = m.nokta[i + 1], z = m.nokta[i + 2];
        const wx = c * x - s * y + p.x, wy = s * x + c * y - p.y;
        g.konum[o] = wx; g.konum[o + 1] = wy; g.konum[o + 2] = z;
        const nx = m.normal[i] / 127, ny = m.normal[i + 1] / 127;
        g.normal[o] = c * nx - s * ny; g.normal[o + 1] = s * nx + c * ny; g.normal[o + 2] = m.normal[i + 2] / 127;
        if (wx < k[0]) k[0] = wx; if (wy < k[1]) k[1] = wy; if (z < k[2]) k[2] = z;
        if (wx > k[3]) k[3] = wx; if (wy > k[4]) k[4] = wy; if (z > k[5]) k[5] = z;
      }
      g.dolu += m.n;
    }
    p.kutu = k;
    for (let i = 0; i < 3; i++) { sinir[i] = Math.min(sinir[i], k[i]); sinir[i + 3] = Math.max(sinir[i + 3], k[i + 3]); }
  }

  function ekle(dizi, noktalar, normal) {            // dörtgen ya da üçgen listesi ekler
    for (const n of noktalar) { dizi.konum.push(n[0], n[1], n[2]); dizi.normal.push(normal[0], normal[1], normal[2]); }
  }
  // kartın kenarları
  const kenar = { konum: [], normal: [] };
  function dortgen(a, b, c, d, n) { ekle(kenar, [a, b, c, a, c, d], n); }
  dortgen([0, 0, -T], [W, 0, -T], [W, 0, 0], [0, 0, 0], [0, 1, 0]);
  dortgen([0, -H, -T], [W, -H, -T], [W, -H, 0], [0, -H, 0], [0, -1, 0]);
  dortgen([0, 0, -T], [0, -H, -T], [0, -H, 0], [0, 0, 0], [-1, 0, 0]);
  dortgen([W, 0, -T], [W, -H, -T], [W, -H, 0], [W, 0, 0], [1, 0, 0]);
  // delik duvarları: kaplamalı delikler metal, montaj delikleri çıplak kart rengi
  const kaplama = { konum: [], normal: [] };
  for (const d of S.delik) {
    const hedef = d.kapli ? kaplama : kenar, r = d.cap / 2, N = 28;
    for (let i = 0; i < N; i++) {
      const a0 = i / N * 2 * Math.PI, a1 = (i + 1) / N * 2 * Math.PI;
      const c0 = Math.cos(a0), s0 = Math.sin(a0), c1 = Math.cos(a1), s1 = Math.sin(a1);
      const p0 = [d.x + r * c0, -d.y + r * s0], p1 = [d.x + r * c1, -d.y + r * s1];
      const v = [[p0[0], p0[1], 0], [p1[0], p1[1], 0], [p1[0], p1[1], -T], [p0[0], p0[1], 0], [p1[0], p1[1], -T], [p0[0], p0[1], -T]];
      const nn = [[-c0, -s0, 0], [-c1, -s1, 0], [-c1, -s1, 0], [-c0, -s0, 0], [-c1, -s1, 0], [-c0, -s0, 0]];
      for (let j = 0; j < 6; j++) { hedef.konum.push(v[j][0], v[j][1], v[j][2]); hedef.normal.push(nn[j][0], nn[j][1], nn[j][2]); }
    }
  }

  function tampon(konum, normal, uv) {
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    const veri = [[0, konum, 3], [1, normal, 3]];
    if (uv) veri.push([2, uv, 2]);
    for (const [yer, d, boyut] of veri) {
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, d instanceof Float32Array ? d : new Float32Array(d), gl.STATIC_DRAW);
      gl.enableVertexAttribArray(yer);
      gl.vertexAttribPointer(yer, boyut, gl.FLOAT, false, 0, 0);
    }
    gl.bindVertexArray(null);
    return { vao: vao, n: konum.length / 3 };
  }
  const CIZ_PARCA = [];                              // {tampon, malzeme}
  for (const ad in AG) CIZ_PARCA.push({ t: tampon(AG[ad].konum, AG[ad].normal), m: MALZ[ad] });
  CIZ_PARCA.sort((a, b) => b.m.alfa - a.m.alfa);     // saydamlar en sona
  const CIZ_KART = [
    { t: tampon(kenar.konum, kenar.normal), m: MALZ._KENAR },
    { t: tampon(kaplama.konum, kaplama.normal), m: MALZ._KAPLAMA },
  ];
  function yuz(z, nz) {
    return tampon([0, -H, z, W, -H, z, W, 0, z, 0, -H, z, W, 0, z, 0, 0, z], [0, 0, nz, 0, 0, nz, 0, 0, nz, 0, 0, nz, 0, 0, nz, 0, 0, nz],
      [0, 1, 1, 1, 1, 0, 0, 1, 1, 0, 0, 0]);
  }
  const UST = yuz(0, 1), ALT = yuz(-T, -1);
  const ZEMIN_Z = Math.min(sinir[2], -T) - 0.6;
  const mx = W / 2, my = -H / 2, ZG = 700;
  const ZEMIN = tampon([mx - ZG, my - ZG, ZEMIN_Z, mx + ZG, my - ZG, ZEMIN_Z, mx + ZG, my + ZG, ZEMIN_Z,
    mx - ZG, my - ZG, ZEMIN_Z, mx + ZG, my + ZG, ZEMIN_Z, mx - ZG, my + ZG, ZEMIN_Z], [0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1]);

  // ------------------------------------------------------------------ gölgelendiriciler
  const KOSE = `#version 300 es
layout(location=0) in vec3 aP; layout(location=1) in vec3 aN; layout(location=2) in vec2 aUV;
uniform mat4 uVP, uG;
out vec3 vP, vN; out vec2 vUV; out vec4 vG;
void main(){ vP=aP; vN=aN; vUV=aUV; vG=uG*vec4(aP+aN*0.12,1.0); gl_Position=uVP*vec4(aP,1.0); }`;
  const PARCA = `#version 300 es
precision highp float;
in vec3 vP, vN; in vec2 vUV; in vec4 vG;
uniform vec3 uGoz, uRenk, uIsik, uArka; uniform float uPuruz, uMetal, uAlfa, uGolgeCoz; uniform int uTur;
uniform sampler2D uDoku, uDokuY; uniform highp sampler2DShadow uGolge;
out vec4 o;
const float PI=3.14159265;
float golge(){
  vec3 c=vG.xyz/vG.w*0.5+0.5;
  if(c.x<0.0||c.x>1.0||c.y<0.0||c.y>1.0||c.z>1.0) return 1.0;
  float s=0.0, e=1.3/uGolgeCoz;
  for(int i=-2;i<=2;i++) for(int j=-2;j<=2;j++) s+=texture(uGolge, vec3(c.xy+vec2(float(i),float(j))*e, c.z-0.0005));
  return s/25.0;
}
// Stüdyo ortamı: açık tavan, koyu zemin ve iki yumuşak ışık kutusu
vec3 ortam(vec3 d, float r){
  vec3 c=mix(vec3(0.10,0.10,0.11), vec3(0.62,0.64,0.67), smoothstep(-0.3,0.9,d.z));
  float y=mix(0.015,0.45,r), g=1.0-0.75*r;
  c+=vec3(2.6)*g*smoothstep(0.86-y,0.95+0.2*y,dot(d,normalize(vec3(-0.55,0.25,0.80))));
  c+=vec3(1.1,1.15,1.25)*g*smoothstep(0.90-y,0.97+0.2*y,dot(d,normalize(vec3(0.85,-0.35,0.40))));
  c+=vec3(0.9)*g*smoothstep(0.93-y,0.98+0.2*y,dot(d,normalize(vec3(-0.2,-0.9,0.38))));
  c+=vec3(1.6)*g*smoothstep(0.86-y,0.95+0.2*y,dot(d,normalize(vec3(0.45,-0.30,-0.84))));
  return c;
}
void main(){
  if(uTur==2){                                   // zemin: yalnızca gölge
    float f=smoothstep(330.0,90.0,length(vP.xy-uRenk.xy));
    o=vec4(uArka*mix(1.0,0.80+0.20*golge(),f),1.0); return;
  }
  vec3 renk=uRenk; float puruz=uPuruz, metal=uMetal, alfa=uAlfa;
  vec3 N=normalize(vN), V=normalize(uGoz-vP);
  if(uTur==1){                                   // kart yüzü: dokudan
    vec4 t=texture(uDoku,vUV);
    if(t.a<0.5) discard;
    vec3 y=texture(uDokuY,vUV).rgb;
    renk=t.rgb; puruz=y.g; metal=y.b;
    vec2 e=1.0/vec2(textureSize(uDokuY,0));
    float hx=texture(uDokuY,vUV+vec2(e.x,0.0)).r-texture(uDokuY,vUV-vec2(e.x,0.0)).r;
    float hy=texture(uDokuY,vUV+vec2(0.0,e.y)).r-texture(uDokuY,vUV-vec2(0.0,e.y)).r;
    N=normalize(vec3(-hx*1.1, hy*1.1, N.z));
  }
  if(dot(N,V)<0.0) N=-N;
  vec3 L=uIsik, Hh=normalize(L+V);
  float nl=max(dot(N,L),0.0), nv=max(dot(N,V),1e-3), nh=max(dot(N,Hh),0.0), vh=max(dot(V,Hh),0.0);
  vec3 F0=mix(vec3(0.04),renk,metal), yayik=renk*(1.0-metal);
  float a=puruz*puruz, a2=a*a, dd=nh*nh*(a2-1.0)+1.0;
  float D=a2/(PI*dd*dd), k=(puruz+1.0)*(puruz+1.0)/8.0;
  float G=(nl/(nl*(1.0-k)+k))*(nv/(nv*(1.0-k)+k));
  vec3 F=F0+(1.0-F0)*pow(1.0-vh,5.0);
  float gg=golge();
  vec3 c=(yayik/PI+D*G*F/(4.0*nl*nv+1e-4))*nl*vec3(2.5,2.45,2.36)*gg;
  c+=yayik*max(dot(N,normalize(vec3(0.7,0.5,0.5))),0.0)*0.18;
  vec3 L2=normalize(vec3(-0.35,0.30,-0.89)), H2=normalize(L2+V);     // alttan ışık (kartın alt yüzü için)
  float nl2=max(dot(N,L2),0.0), nh2=max(dot(N,H2),0.0), d2=nh2*nh2*(a2-1.0)+1.0;
  c+=(yayik/PI+a2/(PI*d2*d2)*F0*0.25)*nl2*vec3(2.3);
  c+=yayik*mix(vec3(0.30,0.30,0.31),vec3(0.46,0.48,0.51),N.z*0.5+0.5)*(0.72+0.28*gg);
  vec3 Fo=F0+(max(vec3(1.0-puruz),F0)-F0)*pow(1.0-nv,5.0)*0.6;
  c+=ortam(reflect(-V,N),puruz)*Fo*(metal>0.5?1.0:0.32)*(0.6+0.4*gg);
  c*=0.92;
  c=clamp((c*(2.51*c+0.03))/(c*(2.43*c+0.59)+0.14),0.0,1.0);
  o=vec4(pow(c,vec3(1.0/2.2)),alfa);
}`;
  const DERINLIK_K = `#version 300 es
layout(location=0) in vec3 aP; uniform mat4 uG; void main(){ gl_Position=uG*vec4(aP,1.0); }`;
  const DERINLIK_P = `#version 300 es
precision highp float; void main(){}`;
  function program(k, p) {
    const pr = gl.createProgram();
    for (const [tur, kod] of [[gl.VERTEX_SHADER, k], [gl.FRAGMENT_SHADER, p]]) {
      const s = gl.createShader(tur);
      gl.shaderSource(s, kod); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      gl.attachShader(pr, s);
    }
    gl.linkProgram(pr);
    if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(pr));
    const u = {};
    const n = gl.getProgramParameter(pr, gl.ACTIVE_UNIFORMS);
    for (let i = 0; i < n; i++) { const ad = gl.getActiveUniform(pr, i).name; u[ad] = gl.getUniformLocation(pr, ad); }
    return { pr: pr, u: u };
  }
  const P_ANA = program(KOSE, PARCA), P_DER = program(DERINLIK_K, DERINLIK_P);

  // ------------------------------------------------------------------ gölge haritası
  // dokunmatik aygıtlarda (telefon, tablet) bellek için gölge haritası küçük tutulur
  const GCOZ = Math.min(navigator.maxTouchPoints > 0 ? 2048 : 4096, gl.getParameter(gl.MAX_TEXTURE_SIZE));
  const gDoku = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, gDoku);
  gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, GCOZ, GCOZ);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_FUNC, gl.LEQUAL);
  const gCerceve = gl.createFramebuffer();
  gl.bindFramebuffer(gl.FRAMEBUFFER, gCerceve);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, gDoku, 0);
  gl.drawBuffers([gl.NONE]); gl.readBuffer(gl.NONE);
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  const ISIK = birim([-0.46, 0.36, 0.81]);          // ana ışığın yönü (yüzeyden ışığa)
  const merkez = [W / 2, -H / 2, (sinir[5] + sinir[2]) / 2];
  const yaricap = 0.5 * Math.hypot(W, H, sinir[5] - sinir[2]) + 6;
  let G_MAT;
  {
    const ileri = [-ISIK[0], -ISIK[1], -ISIK[2]];
    const sag = birim(capraz(ileri, [0, 0, 1])), yukari = capraz(sag, ileri);
    const goz = [merkez[0] + ISIK[0] * yaricap * 2, merkez[1] + ISIK[1] * yaricap * 2, merkez[2] + ISIK[2] * yaricap * 2];
    G_MAT = carp(dik(-yaricap, yaricap, -yaricap, yaricap, 1, yaricap * 4), bakis(goz, sag, yukari, ileri));
  }
  let parcaGoster = true, golgeEski = true;
  function golgeCiz() {
    gl.bindFramebuffer(gl.FRAMEBUFFER, gCerceve);
    gl.viewport(0, 0, GCOZ, GCOZ);
    gl.enable(gl.DEPTH_TEST); gl.depthMask(true);
    gl.clear(gl.DEPTH_BUFFER_BIT);
    gl.useProgram(P_DER.pr);
    gl.uniformMatrix4fv(P_DER.u.uG, false, G_MAT);
    gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(2.0, 4.0);
    const liste = [UST, CIZ_KART[0].t].concat(parcaGoster ? CIZ_PARCA.map((c) => c.t) : []);
    for (const t of liste) { gl.bindVertexArray(t.vao); gl.drawArrays(gl.TRIANGLES, 0, t.n); }
    gl.disable(gl.POLYGON_OFFSET_FILL);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    golgeEski = false;
  }

  // ------------------------------------------------------------------ dokular
  const DOKULAR = {};
  const esyon = gl.getExtension("EXT_texture_filter_anisotropic");
  function dokuYukle(ad, srgb) {
    return new Promise((tamam, hata) => {
      const g = new Image();
      g.onload = () => {
        const t = gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D, t);
        gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
        gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
        gl.texImage2D(gl.TEXTURE_2D, 0, srgb ? gl.SRGB8_ALPHA8 : gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, g);
        gl.generateMipmap(gl.TEXTURE_2D);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
        if (esyon) gl.texParameterf(gl.TEXTURE_2D, esyon.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(8, gl.getParameter(esyon.MAX_TEXTURE_MAX_ANISOTROPY_EXT)));
        DOKULAR[ad] = t; tamam();
      };
      g.onerror = hata;
      g.src = DOKU[ad];
    });
  }

  // ------------------------------------------------------------------ kamera
  const kam = { hedef: merkez.slice(), az: 0, el: 0, uzak: 400, fov: 30 * Math.PI / 180 };
  function eksenler() {
    const ce = Math.cos(kam.el), se = Math.sin(kam.el), ca = Math.cos(kam.az), sa = Math.sin(kam.az);
    const ileri = [-ce * ca, -ce * sa, -se], yukari = [-se * ca, -se * sa, ce];
    return { ileri: ileri, yukari: yukari, sag: capraz(ileri, yukari),
      goz: [kam.hedef[0] - ileri[0] * kam.uzak, kam.hedef[1] - ileri[1] * kam.uzak, kam.hedef[2] - ileri[2] * kam.uzak] };
  }
  const oran = () => cv.width / Math.max(1, cv.height);
  // Verilen kutuyu (x0,y0,z0,x1,y1,z1) verilen açıdan ekrana sığdırır
  function sigdir(kutu, az, el, fov, pay) {
    kam.az = az * Math.PI / 180; kam.el = el * Math.PI / 180; kam.fov = (fov || 30) * Math.PI / 180;
    kam.hedef = [(kutu[0] + kutu[3]) / 2, (kutu[1] + kutu[4]) / 2, (kutu[2] + kutu[5]) / 2];
    const e = eksenler(), ty = Math.tan(kam.fov / 2), tx = ty * oran();
    let uz = 1;
    for (let i = 0; i < 8; i++) {
      const p = [kutu[i & 1 ? 3 : 0] - kam.hedef[0], kutu[i & 2 ? 4 : 1] - kam.hedef[1], kutu[i & 4 ? 5 : 2] - kam.hedef[2]];
      const d = nokta(p, e.ileri);
      uz = Math.max(uz, Math.abs(nokta(p, e.sag)) / tx - d, Math.abs(nokta(p, e.yukari)) / ty - d);
    }
    kam.uzak = uz * (pay || 1.06);
    iste();
  }
  // KiCad koordinatlarıyla bölge: [x0, y0, x1, y1, yükseklik]
  const bolge = (x0, y0, x1, y1, h) => [x0, -y1, 0, x1, -y0, h];
  const GORUNUM = {
    genel: () => sigdir(sinir, -116, 38),
    ust: () => sigdir(sinir, -90, 90, 9),
    alt: () => sigdir(sinir, 90, -90, 9),
    arka: () => sigdir(sinir, 62, 34),
    guc: () => sigdir(bolge(43, 0, 90, 36, 4), -97, 74, 22),
    surucu: () => sigdir(bolge(74, 30, 112, 67.5, 16), -62, 44),
    mcu: () => sigdir(bolge(2, 0, 56, 67.5, 6), -108, 50),
  };

  // ------------------------------------------------------------------ çizim
  let bekleyen = false, hazir = false;
  function iste() { if (!bekleyen && hazir) { bekleyen = true; requestAnimationFrame(ciz); } }
  function boyutla() {
    const o = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.round(cv.clientWidth * o), h = Math.round(cv.clientHeight * o);
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
  }
  function ciz() {
    bekleyen = false;
    boyutla();
    if (golgeEski) golgeCiz();
    const e = eksenler();
    const vp = carp(perspektif(kam.fov, oran(), Math.max(0.5, kam.uzak * 0.03), kam.uzak + 1500), bakis(e.goz, e.sag, e.yukari, e.ileri));
    gl.viewport(0, 0, cv.width, cv.height);
    gl.clearColor(ARKA[0], ARKA[1], ARKA[2], 1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    const u = P_ANA.u;
    gl.useProgram(P_ANA.pr);
    gl.uniformMatrix4fv(u.uVP, false, vp);
    gl.uniformMatrix4fv(u.uG, false, G_MAT);
    gl.uniform3fv(u.uGoz, e.goz); gl.uniform3fv(u.uIsik, ISIK); gl.uniform3fv(u.uArka, ARKA);
    gl.uniform1f(u.uGolgeCoz, GCOZ);
    gl.uniform1i(u.uDoku, 0); gl.uniform1i(u.uDokuY, 1); gl.uniform1i(u.uGolge, 2);
    gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, gDoku);
    function tek(c, tur) {
      gl.uniform1i(u.uTur, tur);
      gl.uniform3fv(u.uRenk, c.m.renk); gl.uniform1f(u.uPuruz, c.m.puruz); gl.uniform1f(u.uMetal, c.m.metal); gl.uniform1f(u.uAlfa, c.m.alfa);
      gl.bindVertexArray(c.t.vao); gl.drawArrays(gl.TRIANGLES, 0, c.t.n);
    }
    // zemin (yalnızca üstten görünür)
    gl.enable(gl.CULL_FACE); gl.cullFace(gl.BACK);
    tek({ t: ZEMIN, m: { renk: [W / 2, -H / 2, 0], puruz: 1, metal: 0, alfa: 1 } }, 2);
    gl.disable(gl.CULL_FACE);
    // kart
    for (const c of CIZ_KART) tek(c, 0);
    for (const [t, ad] of [[UST, "ust"], [ALT, "alt"]]) {
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, DOKULAR[ad]);
      gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, DOKULAR[ad + "_y"]);
      tek({ t: t, m: { renk: [0, 0, 0], puruz: 0.5, metal: 0, alfa: 1 } }, 1);
    }
    // parçalar: önce saydam olmayanlar
    if (parcaGoster) {
      for (const c of CIZ_PARCA) {
        if (c.m.alfa < 1) { gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false); }
        tek(c, 0);
      }
      gl.disable(gl.BLEND); gl.depthMask(true);
    }
    gl.bindVertexArray(null);
  }

  // ------------------------------------------------------------------ parça seçimi
  const etiket = document.getElementById("parca");
  function sec(px, py) {
    const e = eksenler(), ty = Math.tan(kam.fov / 2), tx = ty * oran();
    const nx = (px / cv.clientWidth * 2 - 1) * tx, ny = (1 - py / cv.clientHeight * 2) * ty;
    const d = birim([e.ileri[0] + e.sag[0] * nx + e.yukari[0] * ny, e.ileri[1] + e.sag[1] * nx + e.yukari[1] * ny, e.ileri[2] + e.sag[2] * nx + e.yukari[2] * ny]);
    let en = Infinity, bulunan = null;
    if (parcaGoster) for (const p of S.parca) {
      let t0 = 0, t1 = Infinity;
      for (let i = 0; i < 3 && t0 <= t1; i++) {
        const a = (p.kutu[i] - 0.05 - e.goz[i]) / d[i], b = (p.kutu[i + 3] + 0.05 - e.goz[i]) / d[i];
        t0 = Math.max(t0, Math.min(a, b)); t1 = Math.min(t1, Math.max(a, b));
      }
      if (t0 <= t1 && t0 < en) { en = t0; bulunan = p; }
    }
    etiket.style.visibility = bulunan ? "visible" : "hidden";
    if (bulunan) etiket.textContent = bulunan.ref + " · " + bulunan.deger;
  }

  // ------------------------------------------------------------------ fare / dokunma
  const isaret = new Map();
  let basla = null, oncekiAra = 0, oncekiOrta = null;
  function kaydir(dx, dy) {
    const e = eksenler(), k = 2 * kam.uzak * Math.tan(kam.fov / 2) / cv.clientHeight;
    for (let i = 0; i < 3; i++) kam.hedef[i] += (-dx * e.sag[i] + dy * e.yukari[i]) * k;
  }
  cv.addEventListener("contextmenu", (o) => o.preventDefault());
  cv.addEventListener("pointerdown", (o) => {
    cv.setPointerCapture(o.pointerId);
    isaret.set(o.pointerId, [o.clientX, o.clientY]);
    basla = isaret.size === 1 ? { x: o.clientX, y: o.clientY, t: performance.now(), tus: o.button, ust: o.shiftKey } : null;
    oncekiAra = 0; oncekiOrta = null;
  });
  cv.addEventListener("pointermove", (o) => {
    if (!isaret.has(o.pointerId)) return;
    const eski = isaret.get(o.pointerId);
    isaret.set(o.pointerId, [o.clientX, o.clientY]);
    if (isaret.size === 1) {
      const dx = o.clientX - eski[0], dy = o.clientY - eski[1];
      if (o.buttons & 2 || o.buttons & 4 || o.shiftKey) kaydir(dx, dy);
      else {
        kam.az -= dx * 0.006;
        kam.el = Math.max(-Math.PI / 2, Math.min(Math.PI / 2, kam.el + dy * 0.006));
      }
    } else if (isaret.size === 2) {
      const [a, b] = Array.from(isaret.values());
      const ara = Math.hypot(a[0] - b[0], a[1] - b[1]), orta = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
      if (oncekiAra > 0) {
        kam.uzak = Math.max(8, Math.min(5000, kam.uzak * oncekiAra / ara));
        kaydir(orta[0] - oncekiOrta[0], orta[1] - oncekiOrta[1]);
      }
      oncekiAra = ara; oncekiOrta = orta;
    }
    iste();
  });
  function birak(o) {
    isaret.delete(o.pointerId);
    oncekiAra = 0; oncekiOrta = null;
    if (basla && o.type === "pointerup" && basla.tus === 0 && performance.now() - basla.t < 450 &&
        Math.hypot(o.clientX - basla.x, o.clientY - basla.y) < 7) sec(o.clientX, o.clientY);
    basla = null;
  }
  cv.addEventListener("pointerup", birak);
  cv.addEventListener("pointercancel", birak);
  cv.addEventListener("wheel", (o) => {
    o.preventDefault();
    kam.uzak = Math.max(8, Math.min(5000, kam.uzak * Math.exp(o.deltaY * 0.0012)));
    iste();
  }, { passive: false });
  window.addEventListener("resize", iste);
  for (const d of document.querySelectorAll("#ust button[data-g]")) d.addEventListener("click", () => { boyutla(); GORUNUM[d.dataset.g](); });
  const dugme = document.getElementById("parcalar");
  dugme.addEventListener("click", () => {
    parcaGoster = !parcaGoster; golgeEski = true;
    dugme.classList.toggle("secili", parcaGoster);
    etiket.style.visibility = "hidden";
    iste();
  });

  // ------------------------------------------------------------------ başlat
  if (location.hash.indexOf("cekim") >= 0) document.body.classList.add("cekim");
  Promise.all([dokuYukle("ust", true), dokuYukle("alt", true), dokuYukle("ust_y", false), dokuYukle("alt_y", false)]).then(() => {
    hazir = true;
    boyutla();
    GORUNUM.genel();
    // görüntü almak için (cek.js): window.KART3B.goster("ust") çağrısı o görünümü hemen çizer
    window.KART3B = {
      gorunumler: Object.keys(GORUNUM),
      goster: (ad, parcali) => {
        if (parcali !== undefined && parcali !== parcaGoster) { parcaGoster = parcali; golgeEski = true; }
        boyutla(); GORUNUM[ad](); bekleyen = false; ciz(); gl.finish();
      },
    };
  });
})();
