// Puts the files pdf.js loads by address (scan decoders, standard fonts, character maps) where Next serves them, so nothing comes from another host.
import { cpSync, rmSync } from "node:fs";
rmSync("public/pdfjs", { recursive: true, force: true });
for (const part of ["wasm", "standard_fonts", "cmaps", "iccs"]) cpSync(`node_modules/pdfjs-dist/${part}`, `public/pdfjs/${part}`, { recursive: true, dereference: true });
