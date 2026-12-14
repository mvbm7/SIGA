import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { extname, resolve, sep } from 'node:path';
import { once } from 'node:events';
import { chromium } from 'playwright';

const root = resolve('site');
const mime = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css',
  '.js': 'text/javascript',
  '.json': 'application/json',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
};
const server = createServer(async (request, response) => {
  try {
    const pathname = new URL(request.url, 'http://127.0.0.1').pathname;
    const file = resolve(root, `.${decodeURIComponent(pathname)}${pathname.endsWith('/') ? 'index.html' : ''}`);
    if (!file.startsWith(root + sep)) throw new Error('Caminho fora do portal');
    const data = await readFile(file);
    response.writeHead(200, { 'Content-Type': mime[extname(file)] || 'application/octet-stream' });
    response.end(data);
  } catch {
    response.writeHead(404);
    response.end();
  }
});
server.listen(0, '127.0.0.1');
await once(server, 'listening');

let browser;
try {
  const origin = `http://127.0.0.1:${server.address().port}`;
  const external = [];
  browser = await chromium.launch({ executablePath: process.env.DOCS_CHROMIUM || undefined });
  const page = await browser.newPage();
  page.setDefaultTimeout(8000);
  page.on('pageerror', error => console.error(error.message));
  page.on('console', message => { if (message.type() === 'error') console.error(message.text()); });
  page.on('response', response => { if (!response.ok() || process.env.DOCS_DEBUG) console.error(response.status(), response.url()); });
  if (process.env.DOCS_DEBUG) page.on('worker', worker => console.error('worker', worker.url()));
  page.on('requestfailed', request => console.error(request.failure()?.errorText, request.url()));
  page.on('request', request => {
    if (!request.url().startsWith(origin + '/')) external.push(request.url());
  });
  await page.route('**/*', route =>
    route.request().url().startsWith(origin + '/') ? route.continue() : route.abort());
  await page.goto(origin);
  await page.locator('h1').filter({ hasText: 'Documentação do SIGA' }).waitFor();
  await page.locator('label[title="Ativar tema escuro"]').click();
  await page.locator('body[data-md-color-scheme="slate"]').waitFor();
  await page.locator('label[title="Ativar tema claro"]').click();
  await page.locator('body[data-md-color-scheme="default"]').waitFor();
  const search = page.getByRole('textbox', { name: 'Buscar' });
  await search.click();
  await search.pressSequentially('duplicidade');
  await page.locator('.md-search-result__link').first().waitFor({ state: 'attached' }).catch(async error => {
    throw new Error(await page.locator('.md-search-result__meta').textContent(), { cause: error });
  });
  await page.goto(origin + '/diagramas/');
  await page.locator('img[alt^="Diagrama"]').first().waitFor();
  const diagrams = await page.locator('img[alt^="Diagrama"]').evaluateAll(images =>
    Promise.all(images.map(async image => { await image.decode(); return image.naturalWidth; })));
  if (!diagrams.length || diagrams.some(width => !width)) throw new Error('Diagrama não carregado');
  if (external.length) throw new Error(`Requisições externas no portal: ${external.join(', ')}`);
  console.log('Portal validado em Chromium: navegação, temas, pesquisa e imagens sem tráfego externo.');
} finally {
  await browser?.close();
  server.close();
}
