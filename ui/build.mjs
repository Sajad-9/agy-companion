import fs from "node:fs";
import path from "node:path";
import esbuild from "esbuild";

const rootDir = path.resolve(import.meta.dirname);
const outDir = path.resolve(rootDir, "..", "dist");
fs.mkdirSync(outDir, { recursive: true });

const jsResult = await esbuild.build({
  entryPoints: [path.join(rootDir, "src", "app.ts")],
  bundle: true,
  minify: true,
  format: "iife",
  platform: "browser",
  target: "es2022",
  write: false,
});

const cssText = fs.readFileSync(path.join(rootDir, "src", "styles.css"), "utf8");
const template = fs.readFileSync(path.join(rootDir, "src", "template.html"), "utf8");
const jsCode = jsResult.outputFiles[0].text;

const finalHtml = template
  .replace("/*__APP_CSS__*/", () => cssText)
  .replace("/*__APP_JS__*/", () => jsCode);

const outFile = path.join(outDir, "companion.html");
fs.writeFileSync(outFile, finalHtml, "utf8");
console.log(`Built ${outFile} (${(Buffer.byteLength(finalHtml, "utf8") / 1024).toFixed(1)} KiB)`);
