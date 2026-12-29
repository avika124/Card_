/** Leaving the app for another site (the identity provider). In one place so tests can watch it. */
export const browser = {
  goTo(url: string): void {
    window.location.assign(url);
  },
};
