let worker;
let sequence = 0;
const pending = new Map();

function startWorker() {
  const instance = new Worker(new URL("./roadmap-worker.js", import.meta.url), { type: "module" });
  instance.onmessage = ({ data: { id, result, error } }) => {
    pending.get(id)?.finish(result, error ? new Error(error) : null);
  };
  const failed = () => {
    instance.terminate();
    worker = undefined;
    for (const request of pending.values()) request.finish(null, new Error("Не вдалося запустити планувальник у браузері."));
  };
  instance.onerror = failed;
  instance.onmessageerror = failed;
  return instance;
}

export async function requestRoadmap(profile, signal) {
  signal?.throwIfAborted();
  worker ??= startWorker();
  const id = ++sequence;
  return new Promise((resolve, reject) => {
    function finish(result, error) {
      pending.delete(id);
      signal?.removeEventListener("abort", cancel);
      if (error) reject(error);
      else resolve(result);
    }
    function cancel() {
      finish(null, signal.reason);
    }
    pending.set(id, { finish });
    signal?.addEventListener("abort", cancel, { once: true });
    try {
      worker.postMessage({ id, profile });
    } catch (error) {
      finish(null, error);
    }
  });
}
