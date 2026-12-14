// 与 chery-cloud-sdk 自带 captcha_worker.cjs 一致：隔离执行官方动态 TDC 脚本。
// 本仓库在 Linux CI 上用 stdin/stdout 模式调用，不启用 --socket。
const vm = require('node:vm');
function execute(input) {
  if (!input || typeof input.script !== 'string' || Buffer.byteLength(input.script) > 1000000) throw Error('input');
  const realm = vm.createContext(Object.create(null), { codeGeneration: { strings: false, wasm: false }, microtaskMode: 'afterEvaluate' });
  vm.runInContext('globalThis.window=globalThis;globalThis.self=globalThis;globalThis.console=Object.freeze({log(){},info(){},warn(){},error(){},debug(){}});', realm, { timeout: 100 });
  new vm.Script(input.script, { filename: 'provider-tdc.js' }).runInContext(realm, { timeout: 500 });
  const raw = vm.runInContext('JSON.stringify((function(){var collect=decodeURIComponent(TDC.getData(true));var info=TDC.getInfo();return {collect:collect,tlg:collect.length,eks:info.info,tkid:info.tokenid};})())', realm, { timeout: 500 });
  if (Buffer.byteLength(raw) > 65536) throw Error('output');
  const result = JSON.parse(raw);
  if (typeof result.collect !== 'string' || !result.collect || typeof result.eks !== 'string' || !result.eks) throw Error('shape');
  return result;
}
if (require.main === module) {
  if (process.argv.includes('--socket')) {
    const http = require('node:http'), fs = require('node:fs');
    const socket = process.env.CAPTCHA_WORKER_SOCKET || '/run/captcha/engine.sock';
    process.umask(0o077);
    if (fs.existsSync(socket)) { if (!fs.lstatSync(socket).isSocket()) throw Error('socket path is not a socket'); fs.unlinkSync(socket); }
    const server = http.createServer((req, res) => {
      if (req.method !== 'POST' || req.url !== '/execute') { res.writeHead(404); res.end(); return; }
      let n = 0, parts = [];
      req.on('data', b => { n += b.length; if (n > 1100000) { req.destroy(); return; } parts.push(b); });
      req.on('end', () => {
        try { const result = execute(JSON.parse(Buffer.concat(parts).toString('utf8'))); res.writeHead(200, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(result)); }
        catch { res.writeHead(422, { 'Content-Type': 'application/json' }); res.end('{"error":"runtime_failure"}'); }
      });
    });
    server.headersTimeout = 5000; server.requestTimeout = 5000;
    server.listen(socket, () => fs.chmodSync(socket, 0o600));
  } else {
    let n = 0, parts = [];
    process.stdin.on('data', b => { n += b.length; if (n > 1100000) process.exit(2); parts.push(b); });
    process.stdin.on('end', () => {
      try { process.stdout.write(JSON.stringify(execute(JSON.parse(Buffer.concat(parts).toString('utf8')))) + '\n'); }
      catch { process.stderr.write('runtime_failure\n'); process.exitCode = 2; }
    });
  }
}
module.exports = { execute };
