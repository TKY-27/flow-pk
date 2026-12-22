type Child = Node | string | null | undefined | false;
type Props = Record<string, unknown>;

/** Builds one element. `on*` props are listeners, `class` and `aria-*` are attributes, the rest are DOM properties. */
export function h<K extends keyof HTMLElementTagNameMap>(tag: K, props?: Props | null, ...children: Child[]): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props ?? {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v as EventListener);
    else if (k in el && k !== 'list') (el as unknown as Props)[k] = v;
    else el.setAttribute(k, v === true ? '' : String(v));
  }
  el.append(...children.filter((c): c is Node | string => c !== null && c !== undefined && c !== false));
  return el;
}

const template = document.createElement('template');
/** Parses markup written in this repository. Never pass it text from outside. */
export function svg(markup: string): SVGSVGElement {
  template.innerHTML = markup;
  return template.content.firstElementChild as SVGSVGElement;
}

/** The level mark: a triangle standing on its line. Everything the player should go to, or has chosen, carries it. */
export const levelMark = (cls = 'mark'): SVGSVGElement => svg(`<svg class="${cls}" viewBox="0 0 16 14" aria-hidden="true"><path d="M0 0h16L8 14z"/></svg>`);

/** The wordmark is drawn once, as a symbol in index.html, so that it can be on screen before any script runs. */
export const logo = (): SVGSVGElement => svg('<svg class="logo" viewBox="0 0 694 194" role="img" aria-label="FlowPK"><use href="#logo"/></svg>');
