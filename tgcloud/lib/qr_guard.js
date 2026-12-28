import { api, cache } from 'sdk';
import { pngLuma } from './phase4/qr_png.js';

// Telegram photo sizes and document/static sticker thumbnails are JPEGs.
// Decode only luminance, at half resolution. Bound both memory and work.
const zig = [0,1,8,16,9,2,3,10,17,24,32,25,18,11,4,5,12,19,26,33,40,48,41,34,27,20,13,6,7,14,21,28,
  35,42,49,56,57,50,43,36,29,22,15,23,30,37,44,51,58,59,52,45,38,31,39,46,53,60,61,54,47,55,62,63];
const basis = Array.from({ length: 4 }, (_, i) =>
  Array.from({ length: 8 }, (_, k) => k ? Math.cos((4*i+2)*k*Math.PI/16)/2 : Math.SQRT1_2/2));

function jpegLuma(bytes) {
  if (bytes[0] !== 255 || bytes[1] !== 216 || bytes.length > 5*1024*1024) return;
  let p = 2, w, h, restart = 0;
  const components = [], quant = [], tables = [];
  const word = () => bytes[p++] * 256 + bytes[p++];
  const check = ok => { if (!ok) throw new Error('Unsupported JPEG'); };
  while (p + 4 <= bytes.length) {
    check(bytes[p++] === 255);
    const marker = bytes[p++], end = p + word();
    check(end >= p && end <= bytes.length);
    if (marker === 0xc0) {
      check(bytes[p++] === 8);
      h = word(); w = word();
      const n = bytes[p++];
      check(w && h && w <= 2048 && h <= 2048 && w*h <= 2000000 && (n === 1 || n === 3));
      for (let i = 0; i < n; i++) {
        const id = bytes[p++], sample = bytes[p++], x = sample >> 4, y = sample & 15;
        check(x && y && x <= 2 && y <= 2);
        components.push({ id, x, y, qt: bytes[p++], dc: 0 });
      }
    } else if (marker === 0xdb) {
      while (p < end) {
        const id = bytes[p++]; check(id < 4);
        quant[id] = bytes.subarray(p,p+64); p += 64;
      }
    } else if (marker === 0xc4) {
      while (p < end) {
        const id = bytes[p++], counts = bytes.subarray(p,p+16); p += 16;
        let code = 0;
        const tree = tables[id] = [];
        for (let len = 1; len <= 16; len++) {
          code *= 2;
          for (let j = 0; j < counts[len-1]; j++) tree[(1 << len) + code++] = bytes[p++];
        }
        check(p <= end);
      }
    } else if (marker === 0xdd) restart = word();
    else if (marker === 0xda) {
      check(w && components.length === bytes[p++]);
      for (const c of components) {
        check(c.id === bytes[p++]);
        const selectors = bytes[p++];
        c.dcTable = tables[selectors >> 4]; c.acTable = tables[16 + (selectors & 15)];
      }
      p = end;
      break;
    }
    p = end;
  }
  const Y = components[0];
  if (!Y?.dcTable) return;
  let bits = 0, byte = 0;
  function read(n) {
    let v = 0;
    while (n--) {
      if (!bits) {
        check(p < bytes.length);
        byte = bytes[p++]; bits = 8;
        if (byte === 255) check(bytes[p++] === 0);
      }
      v = v*2 + ((byte >> --bits) & 1);
    }
    return v;
  }
  function symbol(table) {
    let code = 1;
    do {
      code = code*2 + read(1);
      if (table[code] !== undefined) return table[code];
    } while (code < 65536);
    throw new Error('Invalid JPEG code');
  }
  function signed(n) {
    check(n <= 11);
    const v = read(n);
    return n && v < (1 << (n-1)) ? v + 1 - (1 << n) : v;
  }
  const width = Math.ceil(w/2), height = Math.ceil(h/2);
  const grey = new Uint8ClampedArray(width*height), block = new Float32Array(64), tmp = new Float32Array(32);
  let index = 0;
  for (let y = 0; y < height; y += Y.y*4) for (let x = 0; x < width; x += Y.x*4) {
    if (restart && index && index % restart === 0) {
      check(bytes[p++] === 255 && (bytes[p++] & 248) === 208);
      bits = 0;
      for (const c of components) c.dc = 0;
    }
    index++;
    for (const c of components) for (let dy = 0; dy < c.y; dy++) for (let dx = 0; dx < c.x; dx++) {
      const qt = quant[c.qt];
      c.dc += signed(symbol(c.dcTable));
      block.fill(0); block[0] = c.dc * qt[0];
      for (let k = 1; k < 64; k++) {
        const s = symbol(c.acTable);
        if (!s) break;
        k += s >> 4;
        check(k < 64);
        block[zig[k]] = signed(s & 15)*qt[k];
      }
      if (c !== Y) continue;
      for (let i = 0; i < 4; i++) for (let row = 0; row < 8; row++) {
        let v = 0;
        for (let k = 0; k < 8; k++) v += basis[i][k]*block[row*8+k];
        tmp[row*4+i] = v;
      }
      for (let j = 0; j < 4; j++) for (let i = 0; i < 4; i++) {
        let v = 128;
        for (let k = 0; k < 8; k++) v += basis[j][k]*tmp[k*4+i];
        if (x+dx*4+i < width) grey[(y+dy*4+j)*width+x+dx*4+i] = v;
      }
    }
  }
  return { grey, width, height };
}

// A QR finder has concentric 1:1:3:1:1 runs on both axes. Require three
// repeated, similarly sized finders forming the corners of a square.
function hasQr({ grey, width, height }) {
  const centers = [];
  function matches(runs) {
    const u = runs.reduce((a,b) => a+b, 0)/7;
    return u >= 1.4 && runs.every((v,i) => Math.abs(v - (i === 2 ? 3 : 1)*u) < (i === 2 ? 1 : 0.62)*u) ? u : 0;
  }
  for (let y = 0; y < height; y++) {
    const runs = [0,0,0,0,0];
    let dark = false;
    for (let x = 0; x < width; x++) {
      const ink = grey[y*width+x] < 144;
      if (ink !== dark) {
        const size = dark && matches(runs);
        if (size) {
          const cx = Math.floor(x-runs[4]-runs[3]-runs[2]/2);
          const cross = [0,0,0,0,0];
          for (const dir of [-1,1]) {
            let k = 2;
            for (let r = y; r >= 0 && r < height && Math.abs(r-y) < 7*size; r += dir) {
              if ((grey[r*width+cx] < 144) !== (k % 2 === 0)) k += dir;
              if (k < 0 || k > 4) break;
              cross[k]++;
            }
          }
          cross[2]--;
          const sy = matches(cross);
          if (sy && Math.abs(sy-size) < size*0.4) {
            const c = centers.find(a => Math.abs(a.x-cx) < size && y-a.y <= size*3);
            if (c) { c.y += (y-c.y)/++c.n; }
            else if (centers.length < 40) centers.push({ x:cx, y, size, n:1 });
          }
        }
        runs.shift(); runs.push(0); dark = ink;
      }
      runs[4]++;
    }
  }
  const points = centers.filter(c => c.n >= Math.max(2,c.size));
  for (const a of points) for (const b of points) for (const c of points) {
    const dx = b.x-a.x, dy = b.y-a.y, ex = c.x-a.x, ey = c.y-a.y;
    const d = dx*dx+dy*dy;
    if (d < (11*a.size)**2 || Math.abs(dx*ex+dy*ey) > d*0.14 || Math.abs(ex*ex+ey*ey-d) > d*0.28) continue;
    if ([b,c].every(p => Math.abs(p.size-a.size) < a.size*0.35)) return true;
  }
  return false;
}

export async function containsQr(msg) {
  const image = msg.document?.mime_type?.startsWith('image/') && (msg.document.file_size || 0) <= 5242880 ? msg.document
    : msg.sticker && !msg.sticker.is_animated && !msg.sticker.is_video ? msg.sticker : null;
  const photos = msg.photo || [];
  const files = photos.length ? [photos.at(-1), ...photos.slice(0, -1).reverse()] : [image, image?.thumbnail];
  for (const file of files) {
    if (!file?.file_id) continue;
    try {
      const key = file.file_unique_id && 'qr:v2:' + file.file_unique_id;
      const known = key && await cache.get(key).catch(() => null);
      if (known === true) return true;
      if (known === false) continue;
      const bytes = await api.getFileContent(file.file_id);
      const decoded = jpegLuma(bytes) || pngLuma(bytes);
      if (!decoded) continue;
      const inverted = { ...decoded, grey: decoded.grey.map(value => 255 - value) };
      const result = hasQr(decoded) || hasQr(inverted);
      if (key) await cache.set(key, result, { ttl: 3600 }).catch(() => {});
      if (result) return true;
    } catch {}
  }
  return false;
}
