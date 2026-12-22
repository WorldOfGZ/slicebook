/**
 * Whether Slicebook is still open in this browser, for someone who does not stay signed in. The
 * cookie cannot tell: it outlives the page, and many browsers never really close.
 */
const KEY = 'slicebook.open';
/** A page that is loaded again goes away for a moment. */
const RELOAD = 10_000;
/** A page that says nothing for that long has crashed. The server ends its session by then. */
const GONE = 3_600_000;
/** How often an open page says that it is there. */
const BEAT = 300_000;

interface Open {
  /** When each open page said for the last time that it was there. */
  pages: Record<string, number | undefined>;
  /** When the last one was closed. */
  left: number;
}

/** Drawn at random, and forgotten with the page. */
const ME = Math.random().toString(36).slice(2);

function read(): Open {
  const found = JSON.parse(localStorage.getItem(KEY) ?? '{}') as Partial<Open>;
  const pages = Object.entries(found.pages ?? {}).filter(([, at]) => (at ?? 0) > Date.now() - GONE);
  return { pages: Object.fromEntries(pages), left: found.left ?? 0 };
}

/** Say whether this page is there. The storage may be blocked: the server then decides alone. */
function say(here: boolean): void {
  try {
    const { pages, left } = read();
    // One that is not a number is not written.
    pages[ME] = here ? Date.now() : undefined;
    localStorage.setItem(KEY, JSON.stringify({ pages, left: here ? left : Date.now() }));
  } catch {
    // See above.
  }
}

/** Whether another page is open, or this one was a moment ago. */
export function stillOpen(): boolean {
  try {
    const { pages, left } = read();
    return Object.keys(pages).length > 0 || left > Date.now() - RELOAD;
  } catch {
    return true;
  }
}

/** Follow this page until it is closed. `beat` tells the server that someone is there. */
export function follow(beat: () => void): () => void {
  const leave = () => say(false);
  const comeBack = ({ persisted }: PageTransitionEvent) => {
    if (!persisted) return;
    // "Back" shows a page that was left as it was. Whoever presses it may be someone else.
    if (stillOpen()) say(true);
    else window.location.reload();
  };
  say(true);
  const timer = window.setInterval(() => {
    say(true);
    beat();
  }, BEAT);
  window.addEventListener('pagehide', leave);
  window.addEventListener('pageshow', comeBack);
  return () => {
    window.clearInterval(timer);
    window.removeEventListener('pagehide', leave);
    window.removeEventListener('pageshow', comeBack);
    leave();
  };
}
