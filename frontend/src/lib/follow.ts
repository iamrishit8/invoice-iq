/** Whether the chat should scroll to keep up with an answer as it arrives. */

// The reader may be this many pixels short of the end and still count as "at the bottom".
const SLACK = 120;

/** `end` is where the conversation ends on screen, `visible` where the input box starts. */
export function atBottom(end: number, visible: number): boolean {
  return end - visible <= SLACK;
}

/** How far to scroll down so the end is in view. Never scrolls up. */
export function scrollNeeded(end: number, visible: number): number {
  return Math.max(0, end - visible);
}
