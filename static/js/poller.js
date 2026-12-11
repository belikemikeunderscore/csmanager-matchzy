// A polling loop that never overlaps requests.
//
// The next request is scheduled only after the previous one has finished
// (setTimeout chain, not setInterval), so a slow response can never cause two
// requests in flight or an older answer to overwrite a newer one. The delay is
// counted from when the request started, so the cadence stays at `interval`
// while responses are fast. Every run gets a generation number: when the poller
// is stopped or restarted, answers from an earlier generation are dropped.

/**
 * @param {(signal: AbortSignal) => Promise<any>} task  the request to repeat
 * @param {object} options
 * @param {number} options.interval        ms between the end of one request and the next
 * @param {number} [options.maxBackoff]    upper bound for the delay after repeated errors
 * @param {boolean} [options.pauseWhenHidden] stop while the tab is hidden, resume when shown
 * @param {(data:any) => void} [options.onData]
 * @param {(error:Error, failures:number) => boolean|void} [options.onError] return true to stop polling
 * @param {(state:"loading"|"ok"|"error"|"paused") => void} [options.onStateChange]
 */
export function createPoller(task, {
  interval,
  maxBackoff = 15000,
  pauseWhenHidden = true,
  onData,
  onError,
  onStateChange,
} = {}) {
  let running = false;
  let timer = null;
  let controller = null;
  let generation = 0;
  let failures = 0;

  const setState = (state) => onStateChange?.(state);

  // After errors, wait longer each time (2×, 4×, … capped) to spare a down server.
  const nextDelay = () => (failures === 0 ? interval : Math.min(interval * 2 ** failures, maxBackoff));

  function schedule(delay) {
    clearTimeout(timer);
    timer = setTimeout(tick, delay);
  }

  async function tick() {
    timer = null;
    if (!running || controller) return; // stopped, or a request is already in flight
    const myGeneration = generation;
    const startedAt = performance.now();
    controller = new AbortController();
    setState("loading");

    let stopRequested = false;
    try {
      const data = await task(controller.signal);
      if (myGeneration !== generation) return; // stopped/restarted meanwhile: drop it
      failures = 0;
      onData?.(data);
      setState("ok");
    } catch (error) {
      if (myGeneration !== generation) return; // aborted by stop(): not an error
      failures += 1;
      setState("error");
      stopRequested = onError?.(error, failures) === true;
    } finally {
      if (myGeneration === generation) controller = null;
    }

    if (stopRequested) stop();
    else if (running && myGeneration === generation) {
      schedule(Math.max(0, nextDelay() - (performance.now() - startedAt)));
    }
  }

  function start() {
    if (running) return;
    running = true;
    tick();
  }

  function stop({ paused = false } = {}) {
    running = false;
    generation += 1;
    clearTimeout(timer);
    timer = null;
    controller?.abort();
    controller = null;
    if (paused) setState("paused");
  }

  /** Poll now instead of waiting; ignored while a request is in flight. */
  function refreshNow() {
    if (!running) return start();
    if (controller) return;
    clearTimeout(timer);
    tick();
  }

  function onVisibilityChange() {
    if (document.hidden) stop({ paused: true });
    else start();
  }

  function destroy() {
    stop();
    document.removeEventListener("visibilitychange", onVisibilityChange);
    window.removeEventListener("pagehide", destroy);
  }

  if (pauseWhenHidden) document.addEventListener("visibilitychange", onVisibilityChange);
  window.addEventListener("pagehide", destroy);

  return { start, stop, refreshNow, destroy, isRunning: () => running };
}
