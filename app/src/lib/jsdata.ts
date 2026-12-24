// DATABESTANDEN IN DE VORM `window.NAAM = …;` LEZEN, ZONDER ZE UIT TE VOEREN
//
// Een deel van data/ bestaat uit bestanden die een globale variabele zetten
// (benchmark_iv3.js, uwv_beroepen.js, …). Uitvoeren met new Function() vraagt om
// 'unsafe-eval' in de Content-Security-Policy. Deze functie leest ze als
// gegevens: alleen letterlijke waarden (objecten, lijsten, tekst, getallen,
// true/false/null), plus commentaar, enkele aanhalingstekens, sleutels zonder
// aanhalingstekens, komma's aan het eind, tekst die met + aan elkaar staat en
// breuken van getallen (1 / 3). Al het andere (een functieaanroep, een
// variabele, `${…}`) is een fout, nooit code die draait.
//
// scripts/jsdata.test.mjs toetst dit tegen elk databestand in data/.

export class JsDataFout extends Error {
  constructor(melding: string, pos: number) {
    super(`${melding} (positie ${pos})`);
    this.name = 'JsDataFout';
  }
}

const ID_START = /[A-Za-z_$]/;
const ID_DEEL = /[A-Za-z0-9_$]/;

class Lezer {
  i = 0;
  t: string;
  constructor(t: string) { this.t = t; }

  fout(m: string): never { throw new JsDataFout(m, this.i); }

  wit() {
    const t = this.t;
    for (;;) {
      const c = t[this.i];
      if (c === ' ' || c === '\n' || c === '\r' || c === '\t' || c === '﻿' || c === ' ') { this.i++; continue; }
      if (c === '/' && t[this.i + 1] === '/') {
        const e = t.indexOf('\n', this.i);
        this.i = e < 0 ? t.length : e + 1;
        continue;
      }
      if (c === '/' && t[this.i + 1] === '*') {
        const e = t.indexOf('*/', this.i + 2);
        if (e < 0) this.fout('commentaar zonder einde');
        this.i = e + 2;
        continue;
      }
      return;
    }
  }

  waarde(): unknown {
    this.wit();
    const c = this.t[this.i];
    if (c === '{') return this.object();
    if (c === '[') return this.lijst();
    if (c === '"' || c === "'" || c === '`') return this.tekstMetPlus();
    if (c === '-' || c === '+' || c === '.' || (c >= '0' && c <= '9')) return this.getalMetDeling();
    const w = this.woord();
    if (w === 'true') return true;
    if (w === 'false') return false;
    if (w === 'null') return null;
    return this.fout(`onverwacht ${w ? `'${w}'` : `teken '${c ?? 'einde'}'`}`);
  }

  woord(): string {
    let s = '';
    if (!ID_START.test(this.t[this.i] ?? '')) return s;
    while (ID_DEEL.test(this.t[this.i] ?? '')) s += this.t[this.i++];
    return s;
  }

  object(): Record<string, unknown> {
    this.i++; // {
    const o: Record<string, unknown> = {};
    for (;;) {
      this.wit();
      if (this.t[this.i] === '}') { this.i++; break; }
      const c = this.t[this.i];
      let k: string;
      if (c === '"' || c === "'") k = this.tekst();
      else if (c >= '0' && c <= '9') k = String(this.getal());
      else { k = this.woord(); if (!k) this.fout('sleutel verwacht'); }
      this.wit();
      if (this.t[this.i] !== ':') this.fout("':' verwacht");
      this.i++;
      // defineProperty: een sleutel `__proto__` wordt een gewone eigen sleutel,
      // net als bij JSON.parse, en verandert het prototype niet.
      Object.defineProperty(o, k, { value: this.waarde(), enumerable: true, writable: true, configurable: true });
      this.wit();
      if (this.t[this.i] === ',') { this.i++; continue; }
      if (this.t[this.i] === '}') { this.i++; break; }
      this.fout("',' of '}' verwacht");
    }
    return o;
  }

  lijst(): unknown[] {
    this.i++; // [
    const a: unknown[] = [];
    for (;;) {
      this.wit();
      if (this.t[this.i] === ']') { this.i++; break; }
      a.push(this.waarde());
      this.wit();
      if (this.t[this.i] === ',') { this.i++; continue; }
      if (this.t[this.i] === ']') { this.i++; break; }
      this.fout("',' of ']' verwacht");
    }
    return a;
  }

  tekstMetPlus(): string {
    let s = this.tekst();
    for (;;) {
      const terug = this.i;
      this.wit();
      if (this.t[this.i] !== '+') { this.i = terug; return s; }
      this.i++;
      this.wit();
      const c = this.t[this.i];
      if (c !== '"' && c !== "'" && c !== '`') this.fout('na + alleen tekst');
      s += this.tekst();
    }
  }

  tekst(): string {
    const q = this.t[this.i++];
    let s = '';
    for (;;) {
      const c = this.t[this.i++];
      if (c === undefined) this.fout('tekst zonder einde');
      if (c === q) return s;
      if (q === '`' && c === '$' && this.t[this.i] === '{') this.fout('${…} in een databestand');
      if ((c === '\n' || c === '\r') && q !== '`') this.fout('regeleinde in tekst');
      if (c !== '\\') { s += c; continue; }
      const e = this.t[this.i++];
      switch (e) {
        case 'n': s += '\n'; break;
        case 't': s += '\t'; break;
        case 'r': s += '\r'; break;
        case 'b': s += '\b'; break;
        case 'f': s += '\f'; break;
        case 'v': s += '\v'; break;
        case '0': s += '\0'; break;
        case 'u': {
          if (this.t[this.i] === '{') {
            const e2 = this.t.indexOf('}', this.i);
            s += String.fromCodePoint(parseInt(this.t.slice(this.i + 1, e2), 16));
            this.i = e2 + 1;
          } else {
            const h = this.t.slice(this.i, this.i + 4);
            if (!/^[0-9a-fA-F]{4}$/.test(h)) this.fout('ongeldige \\u');
            s += String.fromCharCode(parseInt(h, 16));
            this.i += 4;
          }
          break;
        }
        case 'x': {
          const h = this.t.slice(this.i, this.i + 2);
          if (!/^[0-9a-fA-F]{2}$/.test(h)) this.fout('ongeldige \\x');
          s += String.fromCharCode(parseInt(h, 16));
          this.i += 2;
          break;
        }
        case '\r': if (this.t[this.i] === '\n') this.i++; break; // regelvoortzetting
        case '\n': break;
        default: s += e;
      }
    }
  }

  /** Een getal, of een breuk of product van getallen (`1 / 3` in het
   *  ingroeipad van participatie_model.js). Alleen * en / tussen letterlijke
   *  getallen, van links naar rechts. */
  getalMetDeling(): number {
    let v = this.getal();
    for (;;) {
      const terug = this.i;
      this.wit();
      const op = this.t[this.i];
      if ((op !== '/' && op !== '*') || this.t[this.i + 1] === '/' || this.t[this.i + 1] === '*') { this.i = terug; return v; }
      this.i++;
      this.wit();
      const w = this.getal();
      v = op === '/' ? v / w : v * w;
    }
  }

  getal(): number {
    const m = /^[-+]?(?:\d[\d_]*(?:\.[\d_]*)?|\.\d[\d_]*)(?:[eE][-+]?\d+)?/.exec(this.t.slice(this.i, this.i + 64));
    if (!m) this.fout('getal verwacht');
    this.i += m[0].length;
    return Number(m[0].replaceAll('_', ''));
  }
}

/** Alle toewijzingen `window.NAAM = waarde;` uit een databestand, als gegevens. */
export function leesJsData(tekst: string): Record<string, unknown> {
  const l = new Lezer(tekst);
  const uit: Record<string, unknown> = {};
  for (;;) {
    l.wit();
    if (l.i >= tekst.length) return uit;
    if (l.woord() !== 'window') l.fout("'window.NAAM =' verwacht");
    if (tekst[l.i] !== '.') l.fout("'.' verwacht");
    l.i++;
    const naam = l.woord();
    if (!naam) l.fout('naam verwacht');
    l.wit();
    if (tekst[l.i] !== '=') l.fout("'=' verwacht");
    l.i++;
    uit[naam] = l.waarde();
    l.wit();
    if (tekst[l.i] === ';') l.i++;
  }
}

/** Haal een databestand op en geef de waarde van één globale naam terug. */
export async function laadJsData<T>(pad: string, naam: string): Promise<T> {
  const r = await fetch(pad, { cache: 'no-cache' });
  if (!r.ok) throw new Error(`${pad} niet gevonden (${r.status})`);
  const alles = leesJsData(await r.text());
  if (!(naam in alles)) throw new Error(`${pad} zet geen ${naam}`);
  return alles[naam] as T;
}
