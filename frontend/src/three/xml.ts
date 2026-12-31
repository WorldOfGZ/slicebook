/**
 * Reads the tags of an XML document straight from its bytes. A plate of a slicer is easily a
 * hundred megabytes of text: turning it into strings first takes seconds.
 */
const [LESS, MORE, EQUAL, QUOTE, APOSTROPHE] = [60, 62, 61, 34, 39];
const decoder = new TextDecoder();
const POWERS = Array.from({ length: 16 }, (_, power) => 10 ** power);

export class Tags {
  /** The place of the current attribute, for those who read it without a string. */
  nameStart = 0;
  nameEnd = 0;
  valueStart = 0;
  valueEnd = 0;
  closing = false;
  private at = 0;

  constructor(readonly bytes: Uint8Array) {}

  /** Go to the next tag, and place `nameStart` and `nameEnd` around its name, without prefix. */
  next(): boolean {
    const { bytes } = this;
    const { length } = bytes;
    let at = this.at;
    while (at < length && bytes[at] !== LESS) at += 1;
    at += 1;
    this.closing = bytes[at] === 47;
    if (this.closing) at += 1;
    this.nameStart = at;
    for (; at < length; at += 1) {
      const byte = bytes[at] as number;
      if (byte <= 32 || byte === MORE || byte === 47) break;
      // After a prefix, as in "m:colorgroup".
      if (byte === 58) this.nameStart = at + 1;
    }
    this.nameEnd = this.at = at;
    return at < length;
  }

  /** Go to the next attribute of the current tag. */
  attribute(): boolean {
    const { bytes } = this;
    const { length } = bytes;
    let at = this.at;
    while (at < length && ((bytes[at] as number) <= 32 || bytes[at] === 47)) at += 1;
    this.at = at;
    if (at >= length || bytes[at] === MORE || bytes[at] === LESS) return false;
    this.nameStart = at;
    while (at < length && (bytes[at] as number) > 32 && bytes[at] !== EQUAL && bytes[at] !== MORE) at += 1;
    this.nameEnd = at;
    while (at < length && bytes[at] !== QUOTE && bytes[at] !== APOSTROPHE && bytes[at] !== MORE) at += 1;
    const quote = bytes[at];
    if (at >= length || quote === MORE) {
      // Not an attribute, as in "<?xml ?>".
      this.at = at;
      return false;
    }
    at += 1;
    this.valueStart = at;
    while (at < length && bytes[at] !== quote) at += 1;
    this.valueEnd = at;
    this.at = at + 1;
    return true;
  }

  /** Whether the current name is this one, given as bytes. */
  is(name: Uint8Array): boolean {
    const { bytes, nameStart } = this;
    if (this.nameEnd - nameStart !== name.length) return false;
    for (let i = 0; i < name.length; i += 1) if (bytes[nameStart + i] !== name[i]) return false;
    return true;
  }

  get name(): string {
    return decoder.decode(this.bytes.subarray(this.nameStart, this.nameEnd));
  }

  get value(): string {
    return decoder.decode(this.bytes.subarray(this.valueStart, this.valueEnd));
  }

  /** What is written before the current tag, which closes something. */
  get text(): string {
    const end = this.nameStart - 2;
    return decoder.decode(this.bytes.subarray(this.bytes.lastIndexOf(MORE, end) + 1, end));
  }

  /** The value of the current attribute, as a number. */
  get number(): number {
    const { bytes, valueEnd } = this;
    let at = this.valueStart;
    const negative = bytes[at] === 45;
    if (negative) at += 1;
    let value = 0;
    let digits = 0;
    let whole = -1;
    for (; at < valueEnd; at += 1) {
      const digit = (bytes[at] as number) - 48;
      if (digit >= 0 && digit <= 9) {
        value = value * 10 + digit;
        digits += 1;
      } else if (digit === -2 && whole < 0) whole = digits;
      else return Number(this.value);
    }
    // Beyond, the digits do not fit in a number without a loss.
    if (!digits || digits > 15) return Number(this.value);
    if (whole >= 0) value /= POWERS[digits - whole] as number;
    return negative ? -value : value;
  }

  /** All the attributes of the current tag. */
  attributes(): Record<string, string | undefined> {
    const found: Record<string, string | undefined> = Object.create(null);
    while (this.attribute()) found[this.name] = this.value;
    return found;
  }
}
