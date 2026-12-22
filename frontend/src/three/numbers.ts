/** A list of numbers that grows without copying itself for each triangle. */
abstract class List<T extends Float32Array | Uint32Array> {
  length = 0;

  constructor(private data: T) {}

  protected abstract create(size: number): T;

  /** Make sure that this many more numbers fit. */
  room(more: number): void {
    if (this.length + more <= this.data.length) return;
    const larger = this.create(Math.max(this.data.length * 2, this.length + more));
    larger.set(this.data);
    this.data = larger;
  }

  push(...values: number[]): void {
    this.room(values.length);
    for (const value of values) this.data[this.length++] = value;
  }

  one(value: number): void {
    if (this.length === this.data.length) this.room(1);
    this.data[this.length] = value;
    this.length += 1;
  }

  /** The same for three numbers, which happens millions of times. */
  three(a: number, b: number, c: number): void {
    if (this.length + 3 > this.data.length) this.room(3);
    this.data[this.length] = a;
    this.data[this.length + 1] = b;
    this.data[this.length + 2] = c;
    this.length += 3;
  }

  /** What was added, on its own. */
  done(): T {
    return this.data.slice(0, this.length) as T;
  }

  clear(): void {
    this.length = 0;
  }

  /** What was added, without a copy. Only until something else is added. */
  view(): T {
    return this.data.subarray(0, this.length) as T;
  }
}

export class Numbers extends List<Float32Array> {
  constructor() {
    super(new Float32Array(9 * 1024));
  }

  protected create(size: number): Float32Array {
    return new Float32Array(size);
  }
}

/** For numbers of points and colours, beyond what a Float32Array counts exactly. */
export class Indices extends List<Uint32Array> {
  constructor() {
    super(new Uint32Array(3 * 1024));
  }

  protected create(size: number): Uint32Array {
    return new Uint32Array(size);
  }
}
