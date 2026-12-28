// V8 isolates need no Web TextEncoder to encode Telegram payloads.
export function utf8(text) {
  const output = [];
  for (const character of String(text)) {
    let point = character.codePointAt(0);
    if (point >= 0xd800 && point <= 0xdfff) point = 0xfffd;
    if (point <= 0x7f) output.push(point);
    else if (point <= 0x7ff) output.push(0xc0 | (point >> 6), 0x80 | (point & 63));
    else if (point <= 0xffff) output.push(0xe0 | (point >> 12), 0x80 | ((point >> 6) & 63), 0x80 | (point & 63));
    else output.push(0xf0 | (point >> 18), 0x80 | ((point >> 12) & 63), 0x80 | ((point >> 6) & 63), 0x80 | (point & 63));
  }
  return Uint8Array.from(output);
}
