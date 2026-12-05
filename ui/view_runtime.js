(function () {
  function latest() {
    let generation = 0;
    let controller = null;
    return {
      begin(key) {
        if (controller) controller.abort();
        controller = new AbortController();
        return { generation: ++generation, key, signal: controller.signal };
      },
      current(ticket) {
        return Boolean(ticket && ticket.generation === generation && !ticket.signal.aborted);
      },
      invalidate() {
        generation += 1;
        if (controller) controller.abort();
        controller = null;
      },
    };
  }
  function observeWidth(element, onWidth) {
    let last = 0, frame = null, disposed = false;
    function measure() {
      frame = null;
      if (disposed || !element.isConnected) return;
      const width = Math.floor(element.clientWidth);
      if (width <= 0) { last = 0; return; }
      if (width === last) return;
      last = width;
      onWidth(width);
    }
    function schedule() {
      if (!disposed && frame === null) frame = requestAnimationFrame(measure);
    }
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(schedule);
    if (observer) observer.observe(element);
    else window.addEventListener('resize', schedule);
    schedule();
    return function dispose() {
      disposed = true;
      if (observer) observer.disconnect();
      else window.removeEventListener('resize', schedule);
      if (frame !== null) cancelAnimationFrame(frame);
      frame = null;
    };
  }

  window.ViewRuntime = { latest, observeWidth };
})();
