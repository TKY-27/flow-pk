/** Hands out ranges of a growing pool and takes them back. First fit, neighbours merge. */
export class FreeList {
  /** One past the highest unit in use. */
  end = 0;
  used = 0;
  private holes: { at: number; size: number }[] = [];

  take(size: number): number {
    this.used += size;
    const i = this.holes.findIndex((h) => h.size >= size);
    if (i < 0) {
      this.end += size;
      return this.end - size;
    }
    const hole = this.holes[i]!;
    const { at } = hole;
    hole.at += size;
    hole.size -= size;
    if (hole.size === 0) this.holes.splice(i, 1);
    return at;
  }

  give(at: number, size: number): void {
    if (size === 0) return;
    this.used -= size;
    const i = this.holes.findIndex((h) => h.at > at);
    this.holes.splice(i < 0 ? this.holes.length : i, 0, { at, size });
    const merged: { at: number; size: number }[] = [];
    for (const h of this.holes) {
      const last = merged.at(-1);
      if (last && last.at + last.size === h.at) last.size += h.size;
      else merged.push({ ...h });
    }
    const tail = merged.at(-1);
    if (tail && tail.at + tail.size === this.end) {
      this.end = tail.at;
      merged.pop();
    }
    this.holes = merged;
  }
}
