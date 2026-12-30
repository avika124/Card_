/**
 * Ties a company sign-in to the browser tab that started it.
 *
 * Before leaving for the identity provider the tab makes a random value, keeps it, and sends the
 * server only its hash. When the sign-in comes back, the server hands over a session only to
 * whoever presents the value itself. A sign-in link made by someone else and sent to you therefore
 * cannot sign your browser in to their account.
 */
const KEY = "complyline.ssoKey";

const hex = (bytes: Uint8Array) => Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");

/** Make and keep a new value; returns the hash to send when starting the sign-in. */
export async function newBrowserKey(): Promise<string> {
  const key = hex(crypto.getRandomValues(new Uint8Array(32)));
  window.sessionStorage.setItem(KEY, key);
  return hex(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(key))));
}

/** The kept value, once: it is removed as it is read. Empty when this tab did not start a sign-in. */
export function takeBrowserKey(): string {
  const key = window.sessionStorage.getItem(KEY) ?? "";
  window.sessionStorage.removeItem(KEY);
  return key;
}
