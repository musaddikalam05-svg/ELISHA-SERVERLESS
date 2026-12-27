import { kv } from 'sdk';

// KV caps each JSON value at 64 KiB. Publish the manifest last so readers
// cannot see partially written exam papers or reports. Old parts expire.
export async function saveLarge(key, value, ttl) {
  const raw = JSON.stringify(value);
  if (raw.length <= 15000) return kv.set(key, value, { ttl });
  const version = Date.now().toString(36) + Math.random().toString(36).slice(2, 9);
  const parts = [];
  for (let i = 0; i < raw.length; i += 15000) parts.push(raw.slice(i, i+15000));
  await Promise.all(parts.map((part, i) => kv.set(`${key}:${version}:${i}`, part, { ttl })));
  await kv.set(key, { version, parts: parts.length }, { ttl });
}

export async function loadLarge(key) {
  const value = await kv.get(key);
  if (!value?.version || !value.parts) return value;
  const parts = await Promise.all(Array.from({ length: value.parts }, (_, i) =>
    kv.get(`${key}:${value.version}:${i}`)));
  if (parts.includes(null)) return null;
  return JSON.parse(parts.join(''));
}
