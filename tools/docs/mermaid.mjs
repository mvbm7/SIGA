import { readFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { join } from 'node:path';
import { chromium } from 'playwright';

const require = createRequire(import.meta.url);
const runtime = require.resolve('mermaid/dist/mermaid.min.js');
const directory = process.argv[2];
const diagrams = JSON.parse(await readFile(join(directory, 'diagramas.json'), 'utf8'));
const browser = await chromium.launch({ executablePath: process.env.DOCS_CHROMIUM || undefined });

try {
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 }, deviceScaleFactor: 2 });
  await page.route('**/*', route => route.abort());
  await page.addScriptTag({ path: runtime });
  await page.evaluate(() => window.mermaid.initialize({
    startOnLoad: false,
    securityLevel: 'strict',
    theme: 'neutral',
    fontFamily: 'sans-serif',
    flowchart: { useMaxWidth: false },
  }));
  for (const { id, source, reference } of diagrams) {
    try {
      const diagram = page.locator('#diagram');
      await page.evaluate(async ({ id, source }) => {
        await window.mermaid.parse(source);
        const { svg } = await window.mermaid.render(id, source);
        document.body.innerHTML = '<div id="diagram"></div>';
        const canvas = document.getElementById('diagram');
        canvas.style.cssText = 'display:inline-block;background:white;padding:12px;max-width:100%';
        canvas.innerHTML = svg;
        canvas.querySelector('svg').style.maxWidth = '100%';
        await document.fonts.ready;
      }, { id, source });
      await diagram.screenshot({ path: join(directory, 'diagramas', `${id}.png`) });
    } catch (error) {
      throw new Error(`Diagrama inválido em ${reference}`, { cause: error });
    }
  }
  console.log(`${diagrams.length} diagramas Mermaid validados e renderizados localmente.`);
} finally {
  await browser.close();
}
