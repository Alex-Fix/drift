/**
 * Keeps a video muted on this computer until the returned function is called, which puts `muted` back as it was.
 * Players such as YouTube set `muted` again from their own state, so setting it once is not enough.
 * `captureStream()` still captures a muted element's sound.
 */
export function keepMuted(element: HTMLMediaElement): () => void {
  const wasMuted = element.muted;
  const mute = (): void => {
    if (!element.muted) element.muted = true;
  };
  element.addEventListener("volumechange", mute);
  mute();
  return () => {
    element.removeEventListener("volumechange", mute);
    element.muted = wasMuted;
  };
}
