import { loadPyodide } from "./runtime/pyodide.mjs";

let planner;
async function initialize() {
  const runtime = await loadPyodide({ indexURL: new URL("./runtime/", import.meta.url).href });
  await runtime.loadPackage(["pydantic", "jsonschema"]);
  const response = await fetch(new URL("./studypath.zip", import.meta.url));
  if (!response.ok) throw new Error(`The course bundle could not be loaded (HTTP ${response.status}).`);
  runtime.FS.writeFile("/studypath.zip", new Uint8Array(await response.arrayBuffer()));
  return runtime.runPython(`
import sys
from pathlib import Path
from zipfile import ZipFile

root = Path("/studypath")
bundle = Path("/studypath.zip")
# shutil.unpack_archive silently skips filenames containing consecutive dots.
with ZipFile(bundle) as archive:
    archive.extractall(root)
bundle.unlink()
sys.path.insert(0, str(root))
from roadmaps_mvp.web_plan import make_browser_planner

make_browser_planner(root)
`);
}

self.onmessage = async ({ data: { id, profile } }) => {
  try {
    planner ??= initialize().catch(error => {
      planner = undefined;
      throw error;
    });
    const calculate = await planner;
    const result = JSON.parse(calculate(JSON.stringify(profile)));
    if (result.error) self.postMessage({ id, error: result.error_uk });
    else self.postMessage({ id, result });
  } catch (error) {
    console.error("StudyPath planner failed:", error);
    self.postMessage({ id, error: "Не вдалося завантажити планувальник. Оновіть сторінку й спробуйте ще раз." });
  }
};
