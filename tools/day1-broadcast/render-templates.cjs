const path = require('node:path');
const fs = require('node:fs/promises');
const {bundle} = require('@remotion/bundler');
const {openBrowser, selectComposition, renderStill} = require('@remotion/renderer');
const {resolutions, themes} = require('./design-system/tokens.json');

async function main() {
  const [directory, ...sizes] = process.argv.slice(2);
  if (!directory || !sizes.length || sizes.some(size => !Object.hasOwn(resolutions, size))) {
    throw new Error('Usage: node render-templates.cjs OUTPUT_DIR 8k|4k|1440p|1080p|720p [...]');
  }
  const browser = await openBrowser('chrome', {browserExecutable: process.env.VORTEX_CHROMIUM || null});
  let serveUrl;
  try {
    serveUrl = await bundle({entryPoint: path.join(__dirname, 'index.jsx'), onProgress: () => {}});
    for (const size of sizes) {
      const folder = path.resolve(directory, size);
      await fs.mkdir(folder, {recursive: true});
    }
    for (const theme of Object.keys(themes)) {
      const inputProps = {scene: {theme}};
      const composition = await selectComposition({
        serveUrl, id: 'VortexMaster', inputProps, puppeteerInstance: browser,
      });
      for (const size of sizes) {
        const folder = path.resolve(directory, size);
        const output = path.join(folder, `${theme}.png`);
        await renderStill({
          serveUrl, composition, inputProps, frame: 0,
          scale: resolutions[size], output, puppeteerInstance: browser,
        });
        console.log(`Rendered ${size} ${theme}`);
      }
    }
  } finally {
    await browser.close({silent: true});
    if (serveUrl) await fs.rm(serveUrl, {recursive: true, force: true});
  }
}

main().catch(error => {console.error(error); process.exitCode = 1;});
