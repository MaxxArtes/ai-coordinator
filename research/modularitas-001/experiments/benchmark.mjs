import {spawnSync} from 'node:child_process';
import {isDeepStrictEqual} from 'node:util';
import {performance} from 'node:perf_hooks';
import assert from 'node:assert/strict';
import {reader} from '../prototypes/reader_client.mjs';

const [python, service, task] = process.argv.slice(2);
const start = performance.now();
const serviceClient = reader(python, service, process.env);
const description = await serviceClient.request('describe');
const connect = performance.now() - start;
assert.equal(description.result.effects, false);
assert.equal((await serviceClient.request('route.list', {}, 999)).error,'CONTRACT_UNSUPPORTED');
assert.equal((await serviceClient.request('task.create')).error,'OPERATION_UNAVAILABLE');
assert.equal((await serviceClient.request('task.get',{task_id:task})).result.task.id,task);

function cliRoutes() {
  const result = spawnSync(python,['-m','ai_coordinator.cli','routes'],{encoding:'utf8',timeout:5000});
  assert.equal(result.status,0);
  return JSON.parse(result.stdout);
}
const cli = [];
const persistent = [];
const recordCLI = () => {
  const began = performance.now();
  const value = cliRoutes();
  cli.push(performance.now()-began);
  return value;
};
const recordPersistent = async () => {
  const began = performance.now();
  const value = (await serviceClient.request('route.list')).result;
  persistent.push(performance.now()-began);
  return value;
};
for (let i=0; i<24; i+=1) {
  const first = i%2===0 ? recordCLI() : await recordPersistent();
  const second = i%2===0 ? await recordPersistent() : recordCLI();
  assert(isDeepStrictEqual(first,second), 'route objects disagree at '+i);
}
serviceClient.disconnect();
await assert.rejects(serviceClient.request('route.list'), /DISCONNECTED|DEADLINE/);
const reconnected = reader(python,service,process.env);
assert.equal((await reconnected.request('task.get',{task_id:task})).result.task.id,task);
reconnected.close();
console.log(JSON.stringify({protocol:description.result.contract, samples:cli.length,
  startup_ms:connect, cli_ms:cli, persistent_ms:persistent,reconnected:true,
  route_equal:true, effects_allowed:false}));
