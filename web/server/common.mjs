export class ScoutError extends Error {
  constructor(message, status = 400, code = 'invalid_request') { super(message); this.status = status; this.code = code; }
}
export const normalized = value => String(value).replace(/\s+/g, ' ').trim();
export async function hash(value) {
  return [...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(value)))].map(x => x.toString(16).padStart(2, '0')).join('');
}
export function randomToken() { return [...crypto.getRandomValues(new Uint8Array(32))].map(x => x.toString(16).padStart(2, '0')).join(''); }
export function text(value, name, max = 1000) {
  if (typeof value !== 'string' || !value.trim() || value.length > max) throw new ScoutError(`Invalid ${name}.`);
  return value.trim();
}
export function texts(value, name, max = 5, length = 600) {
  if (!Array.isArray(value) || value.length > max) throw new ScoutError(`Invalid ${name}.`);
  return value.map(v => text(v, name, length));
}
export function publicURL(raw) {
  const u = new URL(raw);
  const h = u.hostname.toLowerCase().replace(/\.$/,'');
  if (u.protocol !== 'https:' || u.username || u.password || (u.port && u.port !== '443') || raw.length > 2000 ||
      !h.includes('.') || h.includes(':') || /^\d+(?:\.\d+){3}$/.test(h) ||
      /(^|\.)(localhost|local|internal|lan|home|test|invalid|example)$/.test(h) || /(^|\.)(metadata\.google\.internal|localtest\.me|nip\.io|sslip\.io)$/.test(h)) {
    throw new ScoutError('The source is not a public HTTPS hostname.');
  }
  u.hash = ''; return u.href;
}
export async function limitedBody(response, max = 1_000_000) {
  if (Number(response.headers.get('content-length')) > max) throw new ScoutError('Source exceeds the size limit.');
  const reader = response.body?.getReader();
  if (!reader) return '';
  let size = 0, chunks = [], decoder = new TextDecoder();
  try {
    for (;;) {
      const {done, value} = await reader.read(); if (done) break;
      size += value.byteLength;
      if (size > max) { await reader.cancel(); throw new ScoutError('Source exceeds the size limit.'); }
      chunks.push(decoder.decode(value, {stream:true}));
    }
    return chunks.join('') + decoder.decode();
  } finally { reader.releaseLock(); }
}
export const objectSchema = properties => ({type:'object', properties, required:Object.keys(properties), additionalProperties:false});
const string = {type:'string',maxLength:600};
const array = (items,maxItems=5) => ({type:'array',items,maxItems});
export const schemas = {
  plan: objectSchema({subquestions:array({...string,maxLength:500},4),query:{...string,maxLength:500}}),
  search: objectSchema({selected_urls:array({...string,maxLength:2000},3)}),
  draft: objectSchema({claims:array(objectSchema({claim:{...string,maxLength:450},passage_ids:array({...string,maxLength:30},3)})),gaps:array({...string,maxLength:500},3)}),
  reflect: objectSchema({query:{...string,maxLength:500},gaps:array({...string,maxLength:500},3)}),
  verify: objectSchema({verdicts:array(objectSchema({claim_id:{...string,maxLength:30},verdict:{type:'string',enum:['supported','contradicted','insufficient']},reason:string,evidence:array(objectSchema({passage_id:{...string,maxLength:30},quote:{...string,maxLength:500}}),3)}))})
};
export const MODEL = 'gpt-5.4-mini-2026-03-17';
// USD * 1,000,000, at published standard prices checked 2026-11-27.
// Reservations include conservative context/output bounds; ambiguous failures retain the reservation.
export const RESERVE = {search:250000, model:50000};
export const MAX_OUTPUT_TOKENS = 4000;
