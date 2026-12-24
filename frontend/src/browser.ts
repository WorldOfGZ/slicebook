/** What depends on the browser and on the address in use. */

const THIS_DEVICE = ['localhost', '127.0.0.1', '[::1]'];

/** How the page came here. The browser knows, whatever the proxy says to the server. */
export function connection(
  location: Pick<Location, 'protocol' | 'hostname'> = window.location,
): 'encrypted' | 'device' | 'clear' {
  if (location.protocol === 'https:') return 'encrypted';
  // Nothing leaves the computer: nobody can listen.
  return THIS_DEVICE.includes(location.hostname) ? 'device' : 'clear';
}

/** Whether an address only works at home. A public link to it would lead visitors nowhere. */
export function isLocal(hostname: string = window.location.hostname): boolean {
  return (
    THIS_DEVICE.includes(hostname) ||
    /^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|169\.254\.)/.test(hostname) ||
    /\.(local|lan|home|internal)$/.test(hostname) ||
    // A name without a dot, or a private IPv6 address.
    !/[.:]/.test(hostname) ||
    /^\[(fe80|f[cd])/i.test(hostname)
  );
}

/**
 * Copy the content of a field. Over plain HTTP browsers hide the clipboard, but still copy a
 * selection. Returns false when neither works: the text is then selected, ready for Ctrl+C.
 */
export async function copyField(field: HTMLInputElement | HTMLTextAreaElement): Promise<boolean> {
  field.select();
  try {
    await navigator.clipboard.writeText(field.value);
    return true;
  } catch {
    return document.execCommand('copy');
  }
}

/** Save data as a file, without a trip through the server. */
export const saveJson = (name: string, data: unknown) =>
  saveText(name, JSON.stringify(data, null, 2), 'application/json');

export function saveText(name: string, text: string, type = 'text/plain'): void {
  const file = new Blob([text], { type });
  const link = document.createElement('a');
  link.href = URL.createObjectURL(file);
  link.download = name;
  link.click();
  URL.revokeObjectURL(link.href);
}

/** Go to an address as a click on a link does. The page stays when a program or a download takes it. */
export function follow(address: string): void {
  const link = document.createElement('a');
  link.href = address;
  // In the page: a browser only opens a program for a link that is there.
  document.body.append(link);
  link.click();
  link.remove();
}

/** Give up the rest of an answer, once its beginning told enough. Nothing waits for that. */
export const drop = (body?: ReadableStream | null): void => void body?.cancel().catch(() => undefined);

/** Whether a click on a link asks for nothing more. With a key, it opens a tab or saves: the browser knows how. */
export const isPlain = ({ altKey, ctrlKey, metaKey, shiftKey }: MouseEvent): boolean =>
  !(altKey || ctrlKey || metaKey || shiftKey);

/** The secret of a one-time link, then out of the address bar and of the history. */
export function takeSecret(): string {
  const secret = window.location.hash.slice(1);
  if (secret) window.history.replaceState(window.history.state, '', window.location.pathname);
  return secret;
}
