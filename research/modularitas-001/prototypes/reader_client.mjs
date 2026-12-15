import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';

export function reader(python, script, env) {
  const child = spawn(python, [script], {env, stdio:['pipe','pipe','ignore']});
  const channel = createInterface({input:child.stdout});
  const pending = new Map();
  let sequence = 0;
  let closed = false;
  function clear(code) {
    closed = true;
    for (const waiter of pending.values()) {
      clearTimeout(waiter.timer);
      waiter.reject(new Error(code));
    }
    pending.clear();
  }
  child.on('error', () => clear('UNAVAILABLE'));
  child.stdin.on('error', () => clear('DISCONNECTED'));
  child.on('close', () => clear('DISCONNECTED'));
  channel.on('line', line => {
    let response;
    try {
      response = JSON.parse(line);
    } catch {
      clear('INVALID_RESPONSE');
      child.kill();
      return;
    }
    const waiter = pending.get(response.id);
    if (!waiter) return;
    pending.delete(response.id);
    clearTimeout(waiter.timer);
    waiter.resolve(response);
  });
  return {
    request(operation, args = {}, version = 1) {
      if (closed) return Promise.reject(new Error('DISCONNECTED'));
      const id = ++sequence;
      return new Promise((resolve, reject) => {
        const timer = setTimeout(() => {
          pending.delete(id);
          reject(new Error('DEADLINE'));
        }, 3000);
        pending.set(id, {resolve, reject, timer});
        child.stdin.write(JSON.stringify({...args, id, version, operation}) + '\n');
      });
    },
    disconnect() { child.kill(); },
    close() { child.stdin.end(); },
  };
}
