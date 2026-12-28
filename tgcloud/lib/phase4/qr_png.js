// Decode the PNG scanlines used by image documents without a native image
// library. Bound the decoded dimensions and require the exact scanline size.
const lengthBase = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258];
const distanceBase = [1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577];
const codeOrder = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15];

function huffman(lengths) {
  const counts = new Uint16Array(16);
  for (const n of lengths) if (n) counts[n]++;
  const first = new Uint16Array(16);
  for (let n = 1; n <= 15; n++) first[n] = (first[n - 1] + counts[n - 1]) << 1;
  const sets = Array.from({ length: 16 }, () => new Map());
  lengths.forEach((n, symbol) => { if (n) sets[n].set(first[n]++, symbol); });
  return sets;
}

const fixedLiteral = huffman(Array.from({ length: 288 }, (_, n) => n < 144 ? 8 : n < 256 ? 9 : n < 280 ? 7 : 8));
const fixedDistance = huffman(Array(32).fill(5));

function inflate(input, size) {
  if (input.length < 6 || (input[0] & 15) !== 8 || (input[1] & 32)) return;
  const out = new Uint8Array(size);
  let bit = 16, offset = 0;
  function read(n) {
    if (bit + n > (input.length - 4) * 8) throw new Error('Truncated PNG data');
    let value = 0;
    for (let i = 0; i < n; i++, bit++) value |= ((input[bit >> 3] >> (bit & 7)) & 1) << i;
    return value;
  }
  function code(tree) {
    let value = 0;
    for (let n = 1; n <= 15; n++) {
      value = (value << 1) | read(1);
      if (tree[n].has(value)) return tree[n].get(value);
    }
    throw new Error('Invalid PNG code');
  }
  let last;
  do {
    last = read(1);
    const type = read(2);
    if (type === 0) {
      bit = (bit + 7) & ~7;
      const n = read(16), check = read(16);
      if ((n ^ check) !== 65535 || offset + n > size) return;
      for (let i = 0; i < n; i++) out[offset++] = read(8);
      continue;
    }
    if (type === 3) return;
    let literal = fixedLiteral, distance = fixedDistance;
    if (type === 2) {
      const count = read(5) + 257, distances = read(5) + 1, codes = read(4) + 4;
      const lengths = Array(19).fill(0);
      for (let i = 0; i < codes; i++) lengths[codeOrder[i]] = read(3);
      const tree = huffman(lengths), expanded = [];
      while (expanded.length < count + distances) {
        const sym = code(tree);
        if (sym < 16) expanded.push(sym);
        else {
          const n = sym === 16 ? read(2) + 3 : sym === 17 ? read(3) + 3 : read(7) + 11;
          if (sym === 16 && !expanded.length) return;
          expanded.push(...Array(n).fill(sym === 16 ? expanded.at(-1) : 0));
        }
      }
      if (expanded.length !== count + distances) return;
      literal = huffman(expanded.slice(0, count));
      distance = huffman(expanded.slice(count));
    }
    for (;;) {
      const symbol = code(literal);
      if (symbol === 256) break;
      if (symbol < 256) {
        if (offset >= size) return;
        out[offset++] = symbol;
        continue;
      }
      const index = symbol - 257;
      if (index >= lengthBase.length) return;
      const length = lengthBase[index] + read(index < 8 || index === 28 ? 0 : (index >> 2) - 1);
      const dist = code(distance);
      if (dist >= distanceBase.length) return;
      const back = distanceBase[dist] + read(dist < 4 ? 0 : (dist >> 1) - 1);
      if (back > offset || offset + length > size) return;
      for (let i = 0; i < length; i++, offset++) out[offset] = out[offset - back];
    }
  } while (!last);
  return offset === size ? out : undefined;
}

function paeth(a, b, c) {
  const target = a + b - c;
  const x = Math.abs(target - a), y = Math.abs(target - b), z = Math.abs(target - c);
  return x <= y && x <= z ? a : y <= z ? b : c;
}

export function pngLuma(bytes) {
  if (bytes.length < 33 || bytes[0] !== 137 || bytes[1] !== 80 || bytes[2] !== 78 || bytes[3] !== 71) return;
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const w = view.getUint32(16), h = view.getUint32(20);
  const depth = bytes[24], type = bytes[25], channels = { 0: 1, 2: 3, 3: 1, 4: 2, 6: 4 }[type];
  if (!w || !h || w * h > 2000000 || !channels || bytes[28] !== 0 ||
      !(depth === 8 || ([0, 3].includes(type) && [1, 2, 4].includes(depth)))) return;
  const parts = [];
  let total = 0, palette, alpha;
  for (let at = 8; at + 12 <= bytes.length;) {
    const size = view.getUint32(at), name = view.getUint32(at + 4);
    if (at + size + 12 > bytes.length) return;
    const chunk = bytes.subarray(at + 8, at + 8 + size);
    if (name === 0x49444154) { parts.push(chunk); total += size; }
    if (name === 0x504c5445) palette = chunk;
    if (name === 0x74524e53) alpha = chunk;
    if (name === 0x49454e44) break;
    at += size + 12;
  }
  if (!total || total > 5 * 1024 * 1024 || (type === 3 && !palette)) return;
  const input = new Uint8Array(total);
  let position = 0;
  for (const chunk of parts) { input.set(chunk, position); position += chunk.length; }
  const stride = Math.ceil(w * channels * depth / 8), step = Math.max(1, channels * depth / 8);
  const raw = inflate(input, (stride + 1) * h);
  if (!raw) return;
  const scale = Math.max(1, Math.ceil(Math.max(w, h) / 750));
  const width = Math.ceil(w / scale), height = Math.ceil(h / scale);
  const grey = new Uint8Array(width * height);
  const mask = (1 << depth) - 1;
  for (let y = 0; y < h; y++) {
    const row = y * (stride + 1);
    const filter = raw[row];
    if (filter > 4) return;
    for (let x = 0; x < stride; x++) {
      const px = row + x + 1;
      const a = x >= step ? raw[px - step] : 0;
      const b = y ? raw[px - stride - 1] : 0;
      const c = y && x >= step ? raw[px - stride - 1 - step] : 0;
      raw[px] += filter === 0 ? 0 : filter === 1 ? a : filter === 2 ? b : filter === 3 ? (a + b) >> 1 : paeth(a, b, c);
    }
    if (y % scale) continue;
    for (let x = 0; x < w; x += scale) {
      const px = row + 1 + Math.floor(x * channels * depth / 8);
      const sample = (raw[px] >> ((8 - depth * ((x % (8 / depth)) + 1)) & 7)) & mask;
      const rgb = type === 3 ? palette.subarray(sample * 3, sample * 3 + 3) : raw.subarray(px, px + 3);
      const luminosity = type === 0 || type === 4 ? sample * 255 / mask : Math.min(...rgb);
      const opacity = type === 3 ? alpha?.[sample] ?? 255 : type === 4 || type === 6 ? raw[px + channels - 1] : 255;
      grey[(y / scale) * width + x / scale] = 255 - ((255 - luminosity) * opacity / 255);
    }
  }
  return { grey, width, height };
}
